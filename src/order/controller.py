from src import db
from src.order.models import Order, OrderImage, OrderValue , OrderFile, OrderSize, OrderDesignFile
from src.production.models import JobMetric, Machine, ProductionStepLog
from flask_login import current_user
from datetime import datetime, date, timedelta, timezone
from typing import Tuple, Dict, Any, List
import traceback
from sqlalchemy import func
import io
import os
import re
import shutil
import uuid
from werkzeug.utils import secure_filename
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, Border, Side, PatternFill
import re
import uuid , logging
from itertools import zip_longest
from src.utils import parse_date_input

logging.basicConfig(level=logging.INFO)
# Add these constants at the top of the file
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'webp'}
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10MB
# Design section: allowed extensions per kind of file
#   corel         -> images and .cdr files
#   texture       -> .upt files only (the table is only for files)
#   texture_image -> images (pictures of the texture)
# .cdr / .upt files are not images and can be bigger.
DESIGN_KIND_EXTENSIONS = {
    'corel': ALLOWED_EXTENSIONS | {'cdr'},
    'texture': {'upt'},
    'texture_image': ALLOWED_EXTENSIONS,
}
LARGE_FILE_EXTENSIONS = {'cdr', 'upt'}
MAX_LARGE_FILE_SIZE = 50 * 1024 * 1024  # 50MB
UPLOAD_FOLDER = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'static', 'uploads', 'orders')
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
# Corel and texture (بافت) files of the design section
DESIGN_UPLOAD_FOLDER = os.path.join(UPLOAD_FOLDER, 'design')
os.makedirs(DESIGN_UPLOAD_FOLDER, exist_ok=True)

def _get_next_form_number():
    """
    Next form number from the highest saved number.
    None means the orders table is empty and the first number must be entered manually.
    """
    max_form_number = db.session.query(func.max(Order.form_number)).scalar()
    if max_form_number is None:
        return None
    return int(max_form_number) + 1


def _parse_manual_form_number(raw) -> Tuple[bool, Any]:
    if raw is None or str(raw).strip() == "":
        return False, {"error": "برای اولین سفارش، شماره فرم را وارد کنید"}
    try:
        form_number = int(str(raw).strip())
    except (TypeError, ValueError):
        return False, {"error": "شماره فرم باید یک عدد صحیح باشد"}
    if form_number < 1:
        return False, {"error": "شماره فرم باید بزرگ‌تر از صفر باشد"}
    return True, form_number


def _as_list(value) -> List[Any]:
    """Normalize a form value (None, a single value or a list) to a list."""
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        return list(value)
    return [value]


def _is_checked(value) -> bool:
    """True for the usual checkbox / JSON truthy values."""
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in ('1', 'true', 'on', 'yes')


def _parse_size_rows(labels, quantities) -> Tuple[bool, Any]:
    """
    Turn the parallel size_label / quantity lists into [(label, quantity), ...].
    Completely empty rows are skipped. Returns (ok, rows) or (False, {"error": ...}).
    """
    labels = _as_list(labels)
    quantities = _as_list(quantities)
    max_len = max(len(labels), len(quantities))
    labels += [""] * (max_len - len(labels))
    quantities += [""] * (max_len - len(quantities))

    rows = []
    for label, qty in zip(labels, quantities):
        label = "" if label is None else str(label).strip()
        qty = "" if qty is None else str(qty).strip()
        if not label and not qty:
            continue
        if len(label) > 100:
            return False, {"error": "نام سایز نباید بیشتر از ۱۰۰ کاراکتر باشد"}
        qty_value = None
        if qty:
            try:
                qty_value = int(qty)
            except ValueError:
                return False, {"error": "تعداد در جدول سایزبندی باید عدد صحیح باشد"}
            if qty_value < 0:
                return False, {"error": "تعداد در جدول سایزبندی نمی‌تواند منفی باشد"}
        rows.append((label or None, qty_value))
    return True, rows


PRINT_FIELDS = ('fusing_type', 'lamination_type', 'cut_type', 'label_type')


def _resolve_new_order_is_roll(form_data) -> bool:
    """
    Roll flag of a new order. The form always sends it. When a caller leaves it out
    (API, duplicate), the order is a roll unless a print/finishing field was given.
    """
    raw = form_data.get('is_roll')
    if raw is not None:
        return _is_checked(raw)
    return not any(form_data.get(field) for field in PRINT_FIELDS)


def _replace_order_sizes(order: Order, has_sizing: bool, rows) -> None:
    """Store the sizing flag and replace all saved size rows of the order."""
    order.sizes.clear()
    if has_sizing and rows:
        order.has_sizing = True
        for position, (label, qty) in enumerate(rows, 1):
            order.sizes.append(OrderSize(position=position, size_label=label, quantity=qty))
    else:
        order.has_sizing = False

def add_order(form_data: Dict[str, Any], files=None) -> Tuple[bool, Dict[str, Any]]:
    try:
        # Debug print the incoming data
        print("Raw form data received:", form_data)
        print("Files received:", files)
        
        # Convert all string values to str type and strip whitespace
        form_data = {k: str(v).strip() if isinstance(v, (str, int, float)) else v 
                    for k, v in form_data.items() if v is not None}
        
        print("Processed form data:", form_data)

        # Customer name is required
        if not form_data.get('customer_name'):
            return False, {"error": "Customer name is required"}

        # First order in an empty table keeps the number the user typed.
        # Later orders continue from the highest saved form number.
        next_form_number = _get_next_form_number()
        if next_form_number is None:
            ok, parsed = _parse_manual_form_number(form_data.get('form_number'))
            if not ok:
                return False, parsed
            form_number = parsed
        else:
            form_number = next_form_number

        # Parse exit dates if provided (supports both Jalali and Gregorian formats)
        exit_from_office_date = parse_date_input(form_data.get('exit_from_office_date'))
        if form_data.get('exit_from_office_date') and exit_from_office_date is None:
            return False, {"error": "Invalid exit from office date format. Use YYYY-MM-DD or YYYY/MM/DD format"}

        exit_from_factory_date = parse_date_input(form_data.get('exit_from_factory_date'))
        if form_data.get('exit_from_factory_date') and exit_from_factory_date is None:
            return False, {"error": "Invalid exit from factory date format. Use YYYY-MM-DD or YYYY/MM/DD format"}

        # Convert numeric fields
        try:
            width = float(form_data['width']) if form_data.get('width') else None
            height = float(form_data['height']) if form_data.get('height') else None
            quantity = int(form_data['quantity']) if form_data.get('quantity') else None
            total_length_meters = float(form_data['total_length_meters']) if form_data.get('total_length_meters') else None
        except ValueError as e:
            return False, {"error": f"Invalid numeric value: {str(e)}"}

        is_roll = _resolve_new_order_is_roll(form_data)

        # Optional sizing table (size label + quantity rows)
        has_sizing = _is_checked(form_data.get('has_sizing'))
        size_rows = []
        if has_sizing:
            ok, parsed = _parse_size_rows(form_data.get('size_labels[]'), form_data.get('size_quantities[]'))
            if not ok:
                return False, parsed
            size_rows = parsed

        created_at = None
        if form_data.get('created_at'):
            created_date = parse_date_input(form_data['created_at'])
            if created_date is None:
                return False, {"error": "Invalid created_at format. Use YYYY-MM-DD or YYYY/MM/DD format"}
            created_at = datetime.combine(created_date, datetime.min.time())

        # Create new order
        new_order = Order(
            form_number=form_number, # Use the auto-generated form number
            customer_name=form_data['customer_name'],
            fabric_density=form_data.get('fabric_density'),
            fabric_cut=form_data.get('fabric_cut'),
            width=width,
            height=height,
            quantity=quantity,
            total_length_meters=total_length_meters,
            is_priority=_is_checked(form_data.get('is_priority')),
            exit_from_office_date=exit_from_office_date,
            exit_from_factory_date=exit_from_factory_date,
            sketch_name=form_data.get('sketch_name'),
            file_name=form_data.get('file_name'),
            office_notes=form_data.get('office_notes'),
            customer_note_to_office=form_data.get('customer_note_to_office'),
            fusing_type=None if is_roll else form_data.get('fusing_type'),
            lamination_type=None if is_roll else form_data.get('lamination_type'),
            cut_type=None if is_roll else form_data.get('cut_type'),
            label_type=None if is_roll else form_data.get('label_type'),
            is_roll=is_roll,
            created_by=current_user.id,
            # Only the order section filled -> the order goes to the design stage automatically
            status=('Design' if (form_data.get('status') or 'Pending') == 'Pending' else form_data.get('status')),
        )
        if created_at is not None:
            new_order.created_at = created_at

        # Add to database
        db.session.add(new_order)
        db.session.flush()

        # --- Save sizing rows ---
        _replace_order_sizes(new_order, has_sizing, size_rows)

        # --- Save Order Values ---
        values = form_data.get('values[]') or form_data.get('values')
        if values:
            # If values is a string (single value), make it a list
            if isinstance(values, str):
                values = [values]
            for idx, value in enumerate(values, 1):
                if value and str(value).strip() != "":
                    db.session.add(OrderValue(order_id=new_order.id, value_index=idx, value=value))
        
        # --- Save Order Files robustly ---
        # Get file display names and file names as lists
        if hasattr(form_data, 'getlist'):
            file_display_names = form_data.getlist('file_display_names[]')
            file_names = form_data.getlist('order_files[]')
        else:
            file_display_names = form_data.get('file_display_names[]') or []
            file_names = form_data.get('order_files[]') or []
            if isinstance(file_display_names, str):
                file_display_names = [file_display_names]
            if isinstance(file_names, str):
                file_names = [file_names]
        # Align lists
        max_len = max(len(file_display_names), len(file_names))
        file_display_names += [""] * (max_len - len(file_display_names))
        file_names += [""] * (max_len - len(file_names))
        # Save only non-empty pairs
        for display_name, file_name in zip(file_display_names, file_names):
            if display_name or file_name:
                order_file = OrderFile(
                    order_id=new_order.id,
                    display_name=display_name,
                    file_name=file_name,
                    uploaded_by=current_user.id
                )
                db.session.add(order_file)
        db.session.commit()

        # Handle image uploads if any
        if files and 'images' in files:
            image_files = files.getlist('images')
            for file in image_files:
                if file and file.filename:
                    success, response = upload_order_image(new_order.id, file)
                    if not success:
                        print(f"Warning: Failed to upload image {file.filename}: {response.get('error')}")

        # Handle corel files and texture table files if any
        _save_design_files_from_request(new_order.id, files, form_data)

        # The design section is filled -> stamp the exit-from-office date automatically
        if _auto_set_exit_from_office_date(new_order, form_data=form_data):
            db.session.commit()

        return True, {
            "message": "Order created successfully",
            "order": new_order.to_dict()
        }

    except Exception as e:
        db.session.rollback()
        # Get the full traceback
        error_traceback = traceback.format_exc()
        print("Error creating order:")
        print(error_traceback)
        # Return the actual error message for debugging
        return False, {"error": f"Failed to create order: {str(e)}\nTraceback: {error_traceback}"}

def get_orders(page: int = 1, per_page: int = 10, search: str = None, status: str = None) -> Tuple[bool, Dict[str, Any]]:
    """
    Get all orders with their details, with pagination and optional search/status filters.
    Returns a tuple of (success, response) where response contains either the orders list or an error message.
    """
    try:
        query = Order.query

        # Apply search filter
        if search:
            query = query.filter(
                db.or_(
                    Order.customer_name.ilike(f'%{search}%'),
                    db.cast(Order.form_number, db.String).ilike(f'%{search}%')
                )
            )
        
        # Apply status filter
        if status and status.lower() != 'all':
            query = query.filter(db.func.lower(Order.status) == status.lower())

        # Order by form_number descending (highest to lowest)
        query = query.order_by(Order.form_number.desc())
        
        # Paginate the results
        pagination = query.paginate(page=page, per_page=per_page, error_out=False)
        
        # Convert orders to list of dictionaries
        orders_list = [order.to_dict() for order in pagination.items]
        
        return True, {
            "message": "Orders retrieved successfully",
            "orders": orders_list,
            "total": pagination.total,
            "pagination": pagination
        }
        
    except Exception as e:
        print(f"Error retrieving orders: {str(e)}")
        return False, {"error": "Failed to retrieve orders"}
    
def get_order_by_id(order_id: int) -> Tuple[bool, Dict[str, Any]]:
    """
    Get a specific order by its ID.
    """
    try:
        order = Order.query.get(order_id)
        if not order:
            return False, {"error": "Order not found"}
        
        return True, {
            "message": "Order retrieved successfully",
            "order": order.to_dict()
        }
        
    except Exception as e:
        print(f"Error retrieving order {order_id}: {str(e)}")
        return False, {"error": f"Failed to retrieve order: {str(e)}"}
    
def delete_order_by_id(order_id: int) -> Tuple[bool , Dict[str, Any]]:
    """
    Delete an order by its ID.
    """
    try:
        order = Order.query.get(order_id)
        if not order:
            return False, {"error": "Order not found"}
        
        design_paths = [f.file_path for f in order.design_files]
        db.session.delete(order)
        db.session.commit()
        for path in design_paths:
            _remove_file_quietly(path)
        
        return True, {
            "message": "سفارش با موفقیت حذف شد",
        }
        
    except Exception as e:
        db.session.rollback()
        print(f"Error deleting order {order_id}: {str(e)}")
        return False, {"error": f"Failed to delete order: {str(e)}"}
    
def update_order_id(order_id: int, form_data: Dict[str, Any], files=None) -> Tuple[bool, Dict[str, Any]]:
    """
    Update an existing order with the provided form data.
    """
    try:
        
        order = Order.query.get(order_id)
        if not order:
            print(f"Order {order_id} not found")
            return False, {"error": "Order not found"}
        
        old_status = order.status

        # Update fields from form_data
        for key, value in form_data.items():
            if key in ('has_sizing', 'sizes', 'is_roll', 'is_priority', 'delivery_date'):
                continue  # handled separately below
            if hasattr(order, key):
                if key == 'created_at' and value:
                    # Parse date (supports both Jalali and Gregorian formats)
                    parsed_date = parse_date_input(value)
                    if parsed_date is None:
                        return False, {"error": f"Invalid created_at format: {value}. Use YYYY-MM-DD or YYYY/MM/DD format"}
                    # Convert date to datetime for created_at field
                    value = datetime.combine(parsed_date, datetime.min.time())
                elif key in ['exit_from_office_date', 'exit_from_factory_date'] and value:
                    # Parse date (supports both Jalali and Gregorian formats)
                    parsed_date = parse_date_input(value)
                    if parsed_date is None:
                        return False, {"error": f"Invalid {key} format: {value}. Use YYYY-MM-DD or YYYY/MM/DD format"}
                    value = parsed_date
                setattr(order, key, value)
            else:
                print(f"Field {key} not found in Order model")
        
        # --- Priority flag ---
        # Form edits send 'edit-is_priority'; JSON callers may send 'is_priority'.
        if 'edit-is_priority' in form_data:
            order.is_priority = _is_checked(form_data.get('edit-is_priority'))
        elif 'is_priority' in form_data:
            order.is_priority = _is_checked(form_data.get('is_priority'))

        # --- Roll flag: a roll has no print/finishing details ---
        # Form edits send 'edit-is_roll'; JSON callers may send 'is_roll'.
        if 'edit-is_roll' in form_data:
            is_roll = _is_checked(form_data.get('edit-is_roll'))
        elif 'is_roll' in form_data:
            is_roll = _is_checked(form_data.get('is_roll'))
        else:
            is_roll = None  # not part of this update, keep what is saved
        if is_roll is not None:
            order.is_roll = is_roll
            if is_roll:
                for field in PRINT_FIELDS:
                    setattr(order, field, None)

        # --- PATCH-like update for Order Values ---
        values = (
            form_data.get('edit-values[]')
            or form_data.get('edit-values')
            or form_data.get('values[]')
            or form_data.get('values')
        )
        if values:
            if isinstance(values, str):
                values = [values]
            values = list(values)
            while len(values) < 8:
                values.append("")
            for idx in range(1, 9):
                value = values[idx - 1] if idx - 1 < len(values) else ""
                order_value = OrderValue.query.filter_by(order_id=order.id, value_index=idx).first()
                if order_value:
                    order_value.value = value
                else:
                    db.session.add(OrderValue(order_id=order.id, value_index=idx, value=value))

        # --- Update the optional sizing table ---
        # Form edits send 'edit-has_sizing' (+ lists); JSON callers may send 'has_sizing' and 'sizes'.
        if 'edit-has_sizing' in form_data:
            has_sizing = _is_checked(form_data.get('edit-has_sizing'))
            labels = form_data.get('edit-size_labels[]')
            quantities = form_data.get('edit-size_quantities[]')
        elif 'has_sizing' in form_data:
            has_sizing = _is_checked(form_data.get('has_sizing'))
            json_sizes = form_data.get('sizes') or []
            labels = [item.get('size_label') for item in json_sizes if isinstance(item, dict)]
            quantities = [item.get('quantity') for item in json_sizes if isinstance(item, dict)]
        else:
            has_sizing = None  # sizing not part of this update, keep what is saved
        if has_sizing is not None:
            size_rows = []
            if has_sizing:
                ok, parsed = _parse_size_rows(labels, quantities)
                if not ok:
                    db.session.rollback()
                    return False, parsed
                size_rows = parsed
            _replace_order_sizes(order, has_sizing, size_rows)

        # Normalize file lists properly
        if hasattr(form_data, 'getlist'):
            file_display_names = form_data.getlist('edit-file_display_names[]')
            file_names = form_data.getlist('edit-file_names[]')
            existing_file_ids = form_data.getlist('existing_file_ids[]')
        else:
            file_display_names = form_data.get('edit-file_display_names[]') or []
            file_names = form_data.get('edit-file_names[]') or []
            existing_file_ids = form_data.get('existing_file_ids[]') or []

            if isinstance(file_display_names, str):
                file_display_names = [file_display_names]
            if isinstance(file_names, str):
                file_names = [file_names]
            if isinstance(existing_file_ids, str):
                existing_file_ids = [existing_file_ids]
            
        # Logging to debug incoming file data from frontend

        # Align all lists to the same length
        max_len = max(len(file_display_names), len(file_names), len(existing_file_ids))
        file_display_names += [""] * (max_len - len(file_display_names))
        file_names += [""] * (max_len - len(file_names))
        existing_file_ids += [""] * (max_len - len(existing_file_ids))

        # --- Update or Add OrderFiles ---
        for file_id, display_name, file_name in zip_longest(existing_file_ids, file_display_names, file_names, fillvalue=""):
            if file_id:
                order_file = OrderFile.query.get(int(file_id))
                if order_file:
                    order_file.display_name = display_name
                    order_file.file_name = file_name
            else:
                if display_name or file_name:
                    new_file = OrderFile(
                        order_id=order.id,
                        display_name=display_name,
                        file_name=file_name,
                        uploaded_by=current_user.id
                    )
                    db.session.add(new_file)

        # Texture table row labels (the "ردیف" text), posted as texture_label_<row_index>
        for key in list(form_data.keys()):
            match = re.fullmatch(r'texture_label_(\d+)', str(key))
            if not match:
                continue
            label = (str(form_data.get(key) or '').strip()[:100]) or None
            for design_file in order.design_files:
                if design_file.kind == OrderDesignFile.KIND_TEXTURE and design_file.row_index == int(match.group(1)):
                    design_file.row_label = label

        # A status the user changed by hand in this save is respected
        _auto_set_exit_from_office_date(order, update_status=(order.status == old_status), form_data=form_data)
        order.updated_at = datetime.utcnow()
        db.session.commit()
        return True, {
            "message": "Order updated successfully",
            "order": order.to_dict()
        }

    except Exception as e:
        db.session.rollback()
        print(f"Error updating order {order_id}: {str(e)}")
        print("Full error details:", traceback.format_exc())
        return False, {"error": f"Failed to update order: {str(e)}"}

def duplicate_order(order_id):
    """
    Duplicate an existing order with a new ID, including its OrderFiles, OrderValues, and OrderImages.
    """
    try:
        # Step 1: Fetch the original order
        success, response = get_order_by_id(order_id)
        if not success or not response.get('order'):
            return False, {"error": "Order not found"}

        original_order = response['order']
        form_number = _get_next_form_number()

        # Step 2: Create new order with copied values
        new_order_data = {
            'form_number': form_number,
            'customer_name': original_order.get('customer_name'),
            'fabric_density': original_order.get('fabric_density'),
            'fabric_cut': original_order.get('fabric_cut'),
            'width': original_order.get('width'),
            'height': original_order.get('height'),
            'quantity': original_order.get('quantity'),
            'total_length_meters': original_order.get('total_length_meters'),
            'is_roll': original_order.get('is_roll', True),
            'fusing_type': original_order.get('fusing_type'),
            'lamination_type': original_order.get('lamination_type'),
            'cut_type': original_order.get('cut_type'),
            'label_type': original_order.get('label_type'),
            'is_priority': original_order.get('is_priority', False),
            'exit_from_office_date': original_order.get('exit_from_office_date'),
            'exit_from_factory_date': original_order.get('exit_from_factory_date'),
            'sketch_name': original_order.get('sketch_name'),
            'file_name': original_order.get('file_name'),
            'status': 'Pending',
            'office_notes': original_order.get('office_notes'),
            'customer_note_to_office': original_order.get('customer_note_to_office')
        }

        success, response = add_order(new_order_data)
        if not success:
            return False, response

        new_order = Order.query.get(response['order']['id'])
        orig_order_obj = Order.query.get(order_id)

        # Step 3: Copy OrderValues
        for val in orig_order_obj.values:
            db.session.add(OrderValue(
                order_id=new_order.id,
                value_index=val.value_index,
                value=val.value
            ))

        # Copy sizing table
        if orig_order_obj.has_sizing:
            new_order.has_sizing = True
            for size in orig_order_obj.sizes:
                new_order.sizes.append(OrderSize(
                    position=size.position,
                    size_label=size.size_label,
                    quantity=size.quantity
                ))

        # Step 4: Copy OrderFiles
        for file in orig_order_obj.files:
            db.session.add(OrderFile(
                order_id=new_order.id,
                file_name=file.file_name,
                display_name=file.display_name,
                uploaded_by=file.uploaded_by
            ))

        # Step 5: Copy OrderImages
        for image in orig_order_obj.images:
            db.session.add(OrderImage(
                order_id=new_order.id,
                filename=image.filename,
                original_filename=image.original_filename,
                file_path=image.file_path,
                file_size=image.file_size,
                mime_type=image.mime_type,
                uploaded_by=image.uploaded_by
            ))

        # Copy corel / texture files (each copy gets its own file on disk)
        for design_file in orig_order_obj.design_files:
            copied = _copy_design_file_on_disk(design_file.file_path, design_file.original_filename)
            if not copied:
                continue
            db.session.add(OrderDesignFile(
                order_id=new_order.id,
                kind=design_file.kind,
                row_index=design_file.row_index,
                row_label=design_file.row_label,
                filename=copied['filename'],
                original_filename=design_file.original_filename,
                file_path=copied['file_path'],
                file_size=design_file.file_size,
                mime_type=design_file.mime_type,
                uploaded_by=design_file.uploaded_by
            ))

        db.session.commit()
        return True, {"order": new_order.to_dict()}

    except Exception as e:
        db.session.rollback()
        print(f"Error in duplicate_order: {str(e)}")
        return False, {"error": "An error occurred while duplicating the order"}

def generate_excel_report(search: str = None, status: str = None) -> Tuple[bool, Dict[str, Any]]:
    """
    Generate a Persian Excel report of orders with RTL layout and formatted columns.
    Returns (success, response) where response contains either the Excel file buffer or an error message.
    """
    try:
        query = Order.query

        # Apply filters
        if search:
            query = query.filter(
                db.or_(
                    Order.customer_name.ilike(f"%{search}%"),
                    db.cast(Order.form_number, db.String).ilike(f"%{search}%")
                )
            )

        if status and status.lower() != 'all':
            query = query.filter(db.func.lower(Order.status) == status.lower())

        orders = query.order_by(Order.created_at.desc()).all()

        wb = Workbook()
        ws = wb.active
        ws.title = "گزارش سفارشات"

        # Set worksheet direction to RTL
        ws.sheet_view.rightToLeft = True

        # Persian headers
        headers = [
            "شماره فرم",
            "نام مشتری",
            "نام طرح",
            "تعداد",
            "متر کل",
            "خروج از دفتر",
            "خروج از کارخانه",
            "اولویت",
            "آخرین بروزرسانی"
        ]

        column_widths = {
            'A': 15,
            'B': 25,
            'C': 25,
            'D': 10,
            'E': 12,
            'F': 18,
            'G': 18,
            'H': 18,
            'I': 20
        }

        for col, width in column_widths.items():
            ws.column_dimensions[col].width = width

        header_font = Font(bold=True, color="FFFFFF", size=11, name="Calibri")
        header_fill = PatternFill(start_color="4F81BD", end_color="4F81BD", fill_type="solid")
        header_alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        data_alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        data_font = Font(name="B Kamran", size=11)

        # Add headers
        for col, header in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col)
            cell.value = header
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = header_alignment

        # Add order data
        for row_idx, order in enumerate(orders, 2):
            values = [
                order.form_number,
                order.customer_name,
                order.sketch_name,
                order.quantity,
                order.total_length_meters,
                order.exit_from_office_date,
                order.exit_from_factory_date,
                "بله" if order.is_priority else "خیر",
                order.updated_at
            ]

            for col_idx, value in enumerate(values, 1):
                cell = ws.cell(row=row_idx, column=col_idx, value=value)
                cell.font = data_font
                cell.alignment = data_alignment

                # Format dates
                if isinstance(value, datetime):
                    cell.number_format = "yyyy-mm-dd hh:mm:ss"
                elif hasattr(value, 'strftime'):
                    cell.number_format = "yyyy-mm-dd"

                # Zebra row fill
                if row_idx % 2 == 0:
                    cell.fill = PatternFill(start_color="F2F2F2", end_color="F2F2F2", fill_type="solid")

        # Borders
        thin_border = Border(
            left=Side(style='thin'),
            right=Side(style='thin'),
            top=Side(style='thin'),
            bottom=Side(style='thin')
        )

        for row in ws.iter_rows(min_row=1, max_row=len(orders)+1, min_col=1, max_col=len(headers)):
            for cell in row:
                cell.border = thin_border

        # Freeze header
        ws.freeze_panes = 'A2'

        # Save to memory
        excel_file = io.BytesIO()
        wb.save(excel_file)
        excel_file.seek(0)

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"گزارش_سفارشات_{timestamp}.xlsx"

        return True, {
            "excel_file_buffer": excel_file,
            "file_name": filename
        }

    except Exception as e:
        print(f"❌ Error generating Excel report: {str(e)}")
        traceback.print_exc()
        return False, {"error": "خطا در تولید فایل اکسل."}

def _allowed_file(filename: str) -> bool:
    """Check if the file extension is allowed"""
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def _ensure_upload_folder():
    """Ensure the upload folder exists"""
    os.makedirs(UPLOAD_FOLDER, exist_ok=True)

def upload_order_image(order_id: int, file) -> Tuple[bool, Dict[str, Any]]:
    """
    Upload an image for an order.
    Returns (success, response) where response contains either the image data or an error message.
    """
    try:
        # Check if order exists
        order = Order.query.get(order_id)
        if not order:
            return False, {"error": "Order not found"}

        # Validate file
        if not file or not file.filename:
            return False, {"error": "No file provided"}
        
        # Check if file has an extension
        original_filename = secure_filename(file.filename)
        if '.' not in original_filename:
            return False, {"error": "File must have an extension"}
        
        if not _allowed_file(original_filename):
            return False, {"error": f"File type not allowed. Allowed types: {', '.join(ALLOWED_EXTENSIONS)}"}
        
        if file.content_length and file.content_length > MAX_FILE_SIZE:
            return False, {"error": f"File too large. Maximum size is {MAX_FILE_SIZE/1024/1024}MB"}

        # Ensure upload folder exists
        _ensure_upload_folder()

        # Generate unique filename
        file_ext = original_filename.rsplit('.', 1)[-1].lower()
        unique_filename = f"{uuid.uuid4().hex}.{file_ext}"
        
        # Save file
        file_path = os.path.join(UPLOAD_FOLDER, unique_filename)
        file.save(file_path)
        
        # Get file size
        file_size = os.path.getsize(file_path)
        
        # Create image record
        image = OrderImage(
            order_id=order_id,
            filename=unique_filename,
            original_filename=original_filename,
            file_path=file_path,
            file_size=file_size,
            mime_type=file.content_type,
            uploaded_by=current_user.id
        )
        
        db.session.add(image)
        db.session.commit()
        
        return True, {
            "message": "Image uploaded successfully",
            "image": image.to_dict()
        }
        
    except Exception as e:
        db.session.rollback()
        print(f"Error uploading image: {str(e)}")
        print(traceback.format_exc())
        return False, {"error": f"Failed to upload image: {str(e)}"}

def delete_order_image(image_id: int) -> Tuple[bool, Dict[str, Any]]:
    """
    Delete an order image.
    Returns (success, response) where response contains either a success message or an error.
    """
    try:
        image = OrderImage.query.get(image_id)
        if not image:
            return False, {"error": "Image not found"}
        
        # Delete file from filesystem
        try:
            if os.path.exists(image.file_path):
                os.remove(image.file_path)
        except Exception as e:
            print(f"Error deleting file: {str(e)}")
        
        # Delete from database
        db.session.delete(image)
        db.session.commit()
        
        return True, {"message": "Image deleted successfully"}
        
    except Exception as e:
        db.session.rollback()
        print(f"Error deleting image: {str(e)}")
        return False, {"error": f"Failed to delete image: {str(e)}"}

def get_order_images(order_id: int) -> Tuple[bool, Dict[str, Any]]:
    """
    Get all images for an order.
    Returns (success, response) where response contains either the images list or an error.
    """
    try:
        order = Order.query.get(order_id)
        if not order:
            return False, {"error": "Order not found"}
        
        images = [image.to_dict() for image in order.images]
        return True, {
            "message": "Images retrieved successfully",
            "images": images
        }
        
    except Exception as e:
        print(f"Error retrieving images: {str(e)}")
        return False, {"error": f"Failed to retrieve images: {str(e)}"}


# ---------------------------------------------------------------------------
# Design section files: corel files and the texture (بافت) table
# ---------------------------------------------------------------------------

def _remove_file_quietly(path: str) -> None:
    try:
        if path and os.path.exists(path):
            os.remove(path)
    except Exception as e:
        print(f"Error deleting file {path}: {str(e)}")


def _copy_design_file_on_disk(source_path: str, original_filename: str):
    """Copy a stored design file to a new unique name. Returns {'filename', 'file_path'} or None."""
    try:
        if not source_path or not os.path.exists(source_path):
            return None
        ext = original_filename.rsplit('.', 1)[-1].lower() if '.' in original_filename else 'jpg'
        filename = f"{uuid.uuid4().hex}.{ext}"
        os.makedirs(DESIGN_UPLOAD_FOLDER, exist_ok=True)
        destination = os.path.join(DESIGN_UPLOAD_FOLDER, filename)
        shutil.copyfile(source_path, destination)
        return {"filename": filename, "file_path": destination}
    except Exception as e:
        print(f"Error copying design file {source_path}: {str(e)}")
        return None


IRAN_TZ = timezone(timedelta(hours=3, minutes=30))  # Tehran, no daylight saving


def _posted_design_input(form_data) -> bool:
    """
    True when the submitted form itself already has something in the design section: a color value
    or a texture-table label (the "ردیف" text), even before any file is uploaded.
    """
    if not form_data:
        return False
    for key in ('edit-values[]', 'values[]', 'values'):
        raw = form_data.get(key)
        if isinstance(raw, str):
            raw = [raw]
        if raw and any(v is not None and str(v).strip() for v in raw):
            return True
    for key in ('fabric_density', 'width', 'height', 'fabric_cut'):
        if str(form_data.get(key) or '').strip():
            return True
    for key, value in form_data.items():
        if re.fullmatch(r'texture_label_\d+', str(key)) and value is not None and str(value).strip():
            return True
    return False


def _design_section_filled(order, form_data=None) -> bool:
    """
    The design section counts as filled as soon as ANY part of it has something: a Corel file,
    a texture picture, a texture-table file, a color value, a dimension or a texture row label.
    A section where nothing was entered (the default) is not filled.
    """
    if OrderDesignFile.query.filter_by(order_id=order.id).first() is not None:
        return True
    if _posted_design_input(form_data):
        return True
    # Dimensions (ابعاد) are empty by default, so any value there means the designer filled them
    if any(v not in (None, '') for v in (order.fabric_density, order.width, order.height, order.fabric_cut)):
        return True
    return any(
        v.value and str(v.value).strip()
        for v in OrderValue.query.filter_by(order_id=order.id).all()
    )


def _auto_set_exit_from_office_date(order, update_status: bool = True, form_data=None) -> bool:
    """
    Automatic things that happen when the design section gets filled (nothing is committed here):
      - "تاریخ خروج از دفتر" is set to today (Tehran date) if it is still empty. A date that is
        already set is never changed.
      - the status moves from Pending/Design to "In Progress" (در حال تولید). Any other status
        (In Progress, Completed, Cancelled...) is left alone. update_status=False skips this
        (used when the user picked a status by hand in the same save).
    Returns True when something was changed.
    """
    if order is None or not _design_section_filled(order, form_data):
        return False
    changed = False
    if not order.exit_from_office_date:
        order.exit_from_office_date = datetime.now(IRAN_TZ).date()
        changed = True
    if update_status and (order.status or 'Pending') in ('Pending', 'Design'):
        order.status = 'In Progress'
        changed = True
    return changed


def upload_design_file(order_id: int, kind: str, row_index, file, row_label=None) -> Tuple[bool, Dict[str, Any]]:
    """
    Store one image of the design section.
    kind is 'corel' or 'texture'; texture files need row_index (1 or more) and may carry
    the row_label (the "ردیف" text the user typed for that row).
    Returns (success, response) with the saved file as {"file": {...}} or {"error": ...}.
    """
    saved_path = None
    try:
        order = Order.query.get(order_id)
        if not order:
            return False, {"error": "Order not found"}

        if kind not in DESIGN_KIND_EXTENSIONS:
            return False, {"error": "Invalid file kind"}

        if kind == OrderDesignFile.KIND_TEXTURE:
            try:
                row_index = int(row_index)
            except (TypeError, ValueError):
                return False, {"error": "Invalid texture row"}
            if row_index < 1:
                return False, {"error": "Invalid texture row"}
        else:
            row_index = None
            row_label = None
        row_label = (str(row_label).strip()[:100] or None) if row_label is not None else None

        if not file or not file.filename:
            return False, {"error": "No file provided"}

        original_filename = secure_filename(file.filename)
        # secure_filename drops non-latin names completely (e.g. Persian file names):
        # keep a readable name from the original upload in that case.
        display_name = os.path.basename(file.filename.replace('\\', '/')).strip() or original_filename
        extension = (display_name.rsplit('.', 1)[-1].lower() if '.' in display_name else '')
        allowed_extensions = set(DESIGN_KIND_EXTENSIONS[kind])
        if not extension or extension not in allowed_extensions:
            return False, {"error": f"File type not allowed. Allowed types: {', '.join(sorted(allowed_extensions))}"}

        os.makedirs(DESIGN_UPLOAD_FOLDER, exist_ok=True)
        unique_filename = f"{uuid.uuid4().hex}.{extension}"
        saved_path = os.path.join(DESIGN_UPLOAD_FOLDER, unique_filename)
        file.save(saved_path)

        file_size = os.path.getsize(saved_path)
        size_limit = MAX_LARGE_FILE_SIZE if extension in LARGE_FILE_EXTENSIONS else MAX_FILE_SIZE
        if file_size > size_limit:
            _remove_file_quietly(saved_path)
            return False, {"error": f"File too large. Maximum size is {size_limit // 1024 // 1024}MB"}

        design_file = OrderDesignFile(
            order_id=order_id,
            kind=kind,
            row_index=row_index,
            row_label=row_label,
            filename=unique_filename,
            original_filename=display_name[:255],
            file_path=saved_path,
            file_size=file_size,
            mime_type=file.content_type or 'application/octet-stream',
            uploaded_by=current_user.id
        )
        db.session.add(design_file)
        db.session.flush()
        _auto_set_exit_from_office_date(order)
        db.session.commit()
        return True, {
            "message": "File uploaded successfully",
            "file": design_file.to_dict(),
            # The upload may have moved the order forward automatically; the edit form shows it right away
            "order": {
                "status": order.status,
                "exit_from_office_date": order.exit_from_office_date.isoformat() if order.exit_from_office_date else None,
            },
        }

    except Exception as e:
        db.session.rollback()
        _remove_file_quietly(saved_path)
        print(f"Error uploading design file: {str(e)}")
        print(traceback.format_exc())
        return False, {"error": f"Failed to upload file: {str(e)}"}


def update_texture_row_label(order_id: int, row_index, row_label) -> Tuple[bool, Dict[str, Any]]:
    """Change the "ردیف" text of one texture table row (stored on every file of that row)."""
    try:
        try:
            row_index = int(row_index)
        except (TypeError, ValueError):
            return False, {"error": "Invalid texture row"}
        label = (str(row_label or '').strip()[:100]) or None
        rows = OrderDesignFile.query.filter_by(
            order_id=order_id, kind=OrderDesignFile.KIND_TEXTURE, row_index=row_index
        ).all()
        for design_file in rows:
            design_file.row_label = label
        db.session.commit()
        return True, {"message": "Row updated successfully"}
    except Exception as e:
        db.session.rollback()
        print(f"Error updating texture row label: {str(e)}")
        return False, {"error": f"Failed to update row: {str(e)}"}


def delete_design_file(file_id: int) -> Tuple[bool, Dict[str, Any]]:
    """Delete one design section file (record and file on disk)."""
    try:
        design_file = OrderDesignFile.query.get(file_id)
        if not design_file:
            return False, {"error": "File not found"}
        path = design_file.file_path
        db.session.delete(design_file)
        db.session.commit()
        _remove_file_quietly(path)
        return True, {"message": "File deleted successfully"}
    except Exception as e:
        db.session.rollback()
        print(f"Error deleting design file: {str(e)}")
        return False, {"error": f"Failed to delete file: {str(e)}"}


def _save_design_files_from_request(order_id: int, files, form_data=None) -> None:
    """
    Save the design files posted with the new order form:
      corel_files          -> corel files (images or .cdr)
      texture_image_files  -> pictures of the texture
      texture_files_<n>    -> files of one texture table row (rows are numbered 1.. in field order)
      texture_label_<n>    -> the "ردیف" text the user typed for that row
    """
    if not files:
        return
    for file in files.getlist('corel_files'):
        if file and file.filename:
            success, response = upload_design_file(order_id, OrderDesignFile.KIND_COREL, None, file)
            if not success:
                print(f"Warning: Failed to upload corel file {file.filename}: {response.get('error')}")

    for file in files.getlist('texture_image_files'):
        if file and file.filename:
            success, response = upload_design_file(order_id, OrderDesignFile.KIND_TEXTURE_IMAGE, None, file)
            if not success:
                print(f"Warning: Failed to upload texture image {file.filename}: {response.get('error')}")

    row_fields = []
    for key in files.keys():
        match = re.fullmatch(r'texture_files_(\d+)', key)
        if match:
            row_fields.append((int(match.group(1)), key))
    for position, (seq, key) in enumerate(sorted(row_fields), 1):
        row_label = form_data.get(f'texture_label_{seq}') if form_data is not None else None
        for file in files.getlist(key):
            if file and file.filename:
                success, response = upload_design_file(order_id, OrderDesignFile.KIND_TEXTURE, position, file, row_label)
                if not success:
                    print(f"Warning: Failed to upload texture file {file.filename}: {response.get('error')}")
