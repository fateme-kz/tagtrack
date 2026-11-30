
from src.order import order_bp
from src.order.controller import (
    add_order, get_orders, get_order_by_id, delete_order_by_id,
    update_order_id, duplicate_order, generate_excel_report,
    upload_order_image, delete_order_image, get_order_images,
    upload_design_file, delete_design_file, update_texture_row_label,
    _get_next_form_number
)
from flask import redirect, render_template, request, jsonify, flash, url_for, send_file, current_app
from flask_login import login_required, current_user
from src.utils.decorators import role_required
from src.order.models import db, Order
from flask_jwt_extended import jwt_required
import traceback
import os , logging
from src.utils.pdf_generator import generate_order_pdf

@order_bp.route('/')
@login_required
@jwt_required()
@role_required('Admin', "OrderManager", 'Designer')
def order_list():
    # Get pagination parameters from URL
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 10, type=int) # Default to 10 items per page

    # Get search and status filters from URL
    search = request.args.get('search')
    status = request.args.get('status')

    success, response = get_orders(page=page, per_page=per_page, search=search, status=status)
    
    if request.is_json:
        if success:
            return jsonify(response)
        # If error and it was a JSON request, return JSON error
        return jsonify(response), 400
    
    if not success:
        flash(response.get('error', 'Failed to load orders'), 'error')
        # Pass an empty pagination object to avoid template errors
        return render_template('order-list.html', orders=[], total=0, pagination=None)
    
    return render_template('order-list.html', 
                         orders=response['orders'], 
                         total=response['total'],
                         pagination=response['pagination'])

@order_bp.route('/', methods=['GET', 'POST'])
@login_required
@jwt_required()
@role_required('Admin', "OrderManager" , "Designer")
def create_order():
    if request.method == 'POST':
        try:
            # Debug print request details
            print("Request method:", request.method)
            print("Request content type:", request.content_type)
            print("Request is_json:", request.is_json)
            print("Request files:", request.files)
            print("Request form:", request.form)
            
            # Check if this is an AJAX request
            is_ajax = request.headers.get('X-Requested-With') == 'XMLHttpRequest' or request.headers.get('Accept') == 'application/json'
            
            # Get form data and handle both JSON and form data
            if request.is_json:
                try:
                    form_data = request.get_json()
                    print("Parsed JSON data:", form_data)
                except Exception as e:
                    print("Error parsing JSON:", str(e))
                    return jsonify({"error": "Invalid JSON data"}), 400
                files = None
            else:
                # Convert form data to dict and handle empty strings
                try:
                    form_data = {
                        key: value if value != '' else None 
                        for key, value in request.form.items()
                    }
                    # Ensure all values for 'values[]' are captured as a list
                    form_data['values[]'] = request.form.getlist('values[]')
                    form_data['order_files[]'] = request.form.getlist('order_files[]')
                    form_data['file_display_names[]'] = request.form.getlist('file_display_names[]')
                    # An unchecked checkbox is not sent, so always report the roll switch state
                    form_data['is_roll'] = '1' if request.form.get('is_roll') else '0'
                    form_data['is_priority'] = '1' if request.form.get('is_priority') else '0'
                    form_data['size_labels[]'] = request.form.getlist('size_labels[]')
                    form_data['size_quantities[]'] = request.form.getlist('size_quantities[]')
                    print("Parsed form data:", form_data)
                except Exception as e:
                    print("Error parsing form data:", str(e))
                    return jsonify({"error": "Invalid form data"}), 400
                
                files = request.files
                print("Files received:", files)
            
            # Validate required fields
            if not form_data.get('customer_name'):
                return jsonify({"error": "Customer name is required"}), 400
            
            # Add order with files
            try:
                success, response = add_order(form_data, files)
                print("Add order response:", success, response)
            except Exception as e:
                print("Error in add_order:", str(e))
                print("Full traceback:", traceback.format_exc())
                return jsonify({"error": f"Error creating order: {str(e)}"}), 500
            
            if success:
                if is_ajax:
                    return jsonify(response), 201
                flash('سفارش با موفقیت ساخته شد', 'success')
                return redirect(url_for('order.order_list'))
            else:
                error_response = {"error": response.get('error', 'Failed to create order')}
                if is_ajax:
                    return jsonify(error_response), 400
                flash(error_response['error'], 'error')
                return redirect(url_for('order.order_list'))

        except Exception as e:
            print(f"Error in create_order route: {str(e)}")
            print("Full error details:", traceback.format_exc())
            error_msg = str(e) if request.is_json else "An error occurred while processing your request"
            error_response = {"error": error_msg}
            if is_ajax:
                return jsonify(error_response), 500
            flash(error_msg, 'error')
            return redirect(url_for('order.order_list'))

    # Handle GET requests (for showing the form)
    if request.is_json:
        return jsonify({"error": "GET method not allowed for JSON requests on this endpoint"}), 405
    
    return render_template('order-list.html')
    
@order_bp.route('/next-form-number')
@login_required
@jwt_required()
@role_required('Admin', "OrderManager" , 'Designer') 
def get_next_form_number():
    """
    Get the next available form number for preview.
    """
    try:
        next_number = _get_next_form_number()
        return jsonify({
            "success": True,
            "manual_required": next_number is None,
            "next_form_number": next_number
        })
    except Exception as e:
        return jsonify({
            "success": False,
            "error": f"Failed to get next form number: {str(e)}"
        }), 500

@order_bp.route('/<id>')
@login_required
@jwt_required()
@role_required('Admin', "OrderManager" , 'Designer') 
def get_order_id(id):
    """
    Get a specific order by its ID.
    """
    success, response = get_order_by_id(id)
    
    if success:
        return jsonify(response)
    return jsonify(response), 404

    
@order_bp.route('/<id>', methods=['DELETE'])
@login_required
@jwt_required()
@role_required('Admin', "OrderManager" , "Designer")
def delete_order(id):
    """
    Delete an order by its ID.
    """
    try:
        success, response = delete_order_by_id(id)
        if success:
            return jsonify({
                "success": True,
                "message": "سفارش با موفقیت حذف شد",
                "order_id": id
            })
        return jsonify({
            "success": False,
            "error": response.get('error', 'Failed to delete order')
        }), 400
    except Exception as e:
        print(f"Error in delete_order route: {str(e)}")
        return jsonify({
            "success": False,
            "error": "An error occurred while deleting the order"
        }), 500
@order_bp.route('/<id>', methods=['PUT', 'PATCH'])
@login_required
@jwt_required()
@role_required('Admin', "OrderManager" , "Designer")
def update_order(id):
    """
    Update an existing order with the provided form data.
    """
    try:
        if request.is_json:
            form_data = request.get_json()
        else:
            form_data = {
                key: value if value != '' else None 
                for key, value in request.form.items()
            }
            # Always get all file display names and file IDs as lists
            form_data['edit-file_display_names[]'] = request.form.getlist('edit-file_display_names[]')
            form_data['existing_file_ids[]'] = request.form.getlist('existing_file_ids[]')
            form_data['edit-values[]'] = request.form.getlist('edit-values[]')
            form_data['edit-file_names[]'] = request.form.getlist('edit-file_names[]')
            # Sizing table: an unchecked checkbox is not sent, so always report its state
            form_data['edit-has_sizing'] = '1' if request.form.get('edit-has_sizing') else '0'
            form_data['edit-is_roll'] = '1' if request.form.get('edit-is_roll') else '0'
            form_data['edit-is_priority'] = '1' if request.form.get('edit-is_priority') else '0'
            form_data['edit-size_labels[]'] = request.form.getlist('edit-size_labels[]')
            form_data['edit-size_quantities[]'] = request.form.getlist('edit-size_quantities[]')
        files = request.files if not request.is_json else None
        success, response = update_order_id(id, form_data, files)
        
        if success:
            return jsonify(response), 200
        return jsonify(response), 400
    
    except Exception as e:
        return jsonify({"error": "An error occurred while updating the order"}), 500

@order_bp.route('/<id>/duplicate', methods=['POST'])
@login_required
@jwt_required()
@role_required('Admin', "OrderManager" , "Designer")
def duplicate_order_route(id):
    """
    Duplicate an existing order with a new ID.
    """
    try:
        success, response = duplicate_order(id)
        if success:
            return jsonify({
                "success": True,
                "message": "سفارش با موفقیت کپی شد!",
                "order": response.get('order')
            })
        return jsonify({
            "success": False,
            "error": response.get('error', 'Failed to duplicate order')
        }), 400
    except Exception as e:
        print(f"Error in duplicate_order route: {str(e)}")
        return jsonify({
            "success": False,
            "error": "An error occurred while duplicating the order"
        }), 500

@order_bp.route('/export/excel')
@login_required
@jwt_required()
@role_required('Admin', "OrderManager" , "Designer")
def export_orders_excel():
    """
    Export orders to an Excel file.
    """
    search = request.args.get('search')
    status = request.args.get('status')
    
    success, response = generate_excel_report(search=search, status=status)

    if not success:
        flash(response.get('error', 'Failed to generate Excel report'), 'error')
        return redirect(url_for('order.order_list'))

    excel_file_buffer = response.get('excel_file_buffer')
    file_name = response.get('file_name', 'orders_report.xlsx')

    return send_file(
        excel_file_buffer,
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        as_attachment=True,
        download_name=file_name
    )

@order_bp.route('/<int:order_id>/images', methods=['POST'])
@login_required
@jwt_required()
@role_required('Admin', "OrderManager" , "Designer")
def upload_image(order_id):
    """
    Upload an image for an order.
    """
    try:
        if 'file' not in request.files:
            return jsonify({"error": "No file part"}), 400
        
        file = request.files['file']
        if not file.filename:
            return jsonify({"error": "No selected file"}), 400
        
        success, response = upload_order_image(order_id, file)
        if success:
            return jsonify(response), 201
        return jsonify(response), 400
        
    except Exception as e:
        print(f"Error in upload_image route: {str(e)}")
        return jsonify({"error": "An error occurred while uploading the image"}), 500

@order_bp.route('/<int:order_id>/images', methods=['GET'])
@login_required
@jwt_required()
@role_required('Admin', "OrderManager" , "Designer")
def get_images(order_id):
    """
    Get all images for an order.
    """
    try:
        success, response = get_order_images(order_id)
        if success:
            return jsonify(response)
        return jsonify(response), 404
        
    except Exception as e:
        print(f"Error in get_images route: {str(e)}")
        return jsonify({"error": "An error occurred while retrieving images"}), 500

@order_bp.route('/images/<int:image_id>', methods=['DELETE'])
@login_required
@jwt_required()
@role_required('Admin', "OrderManager" , "Designer")
def delete_image(image_id):
    """
    Delete an order image.
    """
    try:
        success, response = delete_order_image(image_id)
        if success:
            return jsonify(response)
        return jsonify(response), 404
        
    except Exception as e:
        print(f"Error in delete_image route: {str(e)}")
        return jsonify({"error": "An error occurred while deleting the image"}), 500

@order_bp.route('/images/<int:image_id>', methods=['GET'])
@login_required
@jwt_required()
@role_required('Admin', "OrderManager" , 'Designer')
def serve_image(image_id):
    """
    Serve an order image.
    """
    try:
        from src.order.models import OrderImage
        image = OrderImage.query.get(image_id)
        if not image:
            return jsonify({"error": "Image not found"}), 404
            
        if not os.path.exists(image.file_path):
            return jsonify({"error": "Image file not found"}), 404
            
        return send_file(
            image.file_path,
            mimetype=image.mime_type,
            as_attachment=False
        )
        
    except Exception as e:
        print(f"Error in serve_image route: {str(e)}")
        return jsonify({"error": "An error occurred while serving the image"}), 500

@order_bp.route('/<int:order_id>/design-files', methods=['POST'])
@login_required
@jwt_required()
@role_required('Admin', "OrderManager" , "Designer")
def upload_design_file_route(order_id):
    """
    Upload one corel file or texture (بافت) table file for an order.
    Form fields: file, kind ('corel' or 'texture'), row_index (texture only).
    """
    try:
        if 'file' not in request.files:
            return jsonify({"error": "No file part"}), 400
        file = request.files['file']
        if not file.filename:
            return jsonify({"error": "No selected file"}), 400

        success, response = upload_design_file(
            order_id,
            request.form.get('kind'),
            request.form.get('row_index'),
            file,
            request.form.get('row_label')
        )
        if success:
            return jsonify(response), 201
        return jsonify(response), 400
    except Exception as e:
        print(f"Error in upload_design_file_route: {str(e)}")
        return jsonify({"error": "An error occurred while uploading the file"}), 500

@order_bp.route('/<int:order_id>/design-files/row-label', methods=['PATCH'])
@login_required
@jwt_required()
@role_required('Admin', "OrderManager" , "Designer")
def update_texture_row_label_route(order_id):
    """
    Change the "ردیف" text of one texture table row.
    JSON or form fields: row_index, row_label.
    """
    try:
        data = request.get_json(silent=True) or request.form
        success, response = update_texture_row_label(order_id, data.get('row_index'), data.get('row_label'))
        if success:
            return jsonify(response)
        return jsonify(response), 400
    except Exception as e:
        print(f"Error in update_texture_row_label_route: {str(e)}")
        return jsonify({"error": "An error occurred while updating the row"}), 500

@order_bp.route('/design-files/<int:file_id>', methods=['DELETE'])
@login_required
@jwt_required()
@role_required('Admin', "OrderManager" , "Designer")
def delete_design_file_route(file_id):
    """
    Delete a corel file or texture table file.
    """
    try:
        success, response = delete_design_file(file_id)
        if success:
            return jsonify(response)
        return jsonify(response), 404
    except Exception as e:
        print(f"Error in delete_design_file_route: {str(e)}")
        return jsonify({"error": "An error occurred while deleting the file"}), 500

@order_bp.route('/design-files/<int:file_id>', methods=['GET'])
@login_required
@jwt_required()
@role_required('Admin', "OrderManager" , 'Designer')
def serve_design_file(file_id):
    """
    Show a corel file or texture table file (opens in the browser).
    """
    try:
        from src.order.models import OrderDesignFile
        design_file = OrderDesignFile.query.get(file_id)
        if not design_file:
            return jsonify({"error": "File not found"}), 404
        if not os.path.exists(design_file.file_path):
            return jsonify({"error": "File not found on disk"}), 404
        # Images open in the browser; other files (.upt) cannot be shown, so they are downloaded
        is_image = (design_file.mime_type or '').startswith('image/')
        return send_file(
            design_file.file_path,
            mimetype=design_file.mime_type if is_image else 'application/octet-stream',
            as_attachment=not is_image,
            download_name=design_file.original_filename
        )
    except Exception as e:
        print(f"Error in serve_design_file: {str(e)}")
        return jsonify({"error": "An error occurred while serving the file"}), 500

@order_bp.route('/files/<int:file_id>', methods=['GET'])
def serve_order_file(file_id):
    """
    Serve an order file by its ID.
    """
    from src.order.models import OrderFile
    import os
    file = OrderFile.query.get(file_id)
    if not file or not os.path.exists(file.file_path):
        return jsonify({"error": "File not found"}), 404
    return send_file(file.file_path, as_attachment=False)

@order_bp.route('/<int:order_id>/download-pdf')
@login_required
@jwt_required()
@role_required('Admin', "OrderManager" , 'Designer')
def download_order_pdf(order_id):
    """
    Generate and download a PDF report for a specific order.
    """
    try:
        success, response = generate_order_pdf(order_id)
        if success:
            return send_file(
                response['pdf_buffer'],
                mimetype='application/pdf',
                as_attachment=True,
                download_name=response['filename']
            )
        return jsonify({"error": response.get('error', 'Failed to generate PDF')}), 400
    except Exception as e:
        print(f"Error in download_order_pdf route: {str(e)}")
        return jsonify({"error": "An error occurred while generating the PDF"}), 500