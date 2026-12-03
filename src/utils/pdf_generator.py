from src.production.models import JobMetric, Machine, ProductionStepLog
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.colors import black, white, grey
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageTemplate, Frame, PageBreak, NextPageTemplate, Image
from reportlab.lib.enums import TA_RIGHT, TA_CENTER, TA_LEFT
from reportlab.lib.units import cm
import arabic_reshaper
from bidi.algorithm import get_display
import io
from datetime import datetime, date
from typing import Tuple, Dict, Any
from src.order.models import Order, OrderValue
import traceback
import os
import jdatetime
from datetime import datetime
from dateutil import parser
from reportlab.lib import colors

# Register Persian font
try:
    font_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'static', 'fonts', 'Vazir.ttf')
    if os.path.exists(font_path):
        pdfmetrics.registerFont(TTFont('Vazir', font_path))
        print(f"Persian font 'Vazir' registered from {font_path}")
    else:
        print(f"Font file not found at {font_path}")
        # Try alternative font paths
        alt_font_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'static', 'fonts', 'Vazir.woff')
        if os.path.exists(alt_font_path):
            pdfmetrics.registerFont(TTFont('Vazir', alt_font_path))
            print(f"Persian font 'Vazir' registered from {alt_font_path}")
        else:
            print("No Persian font found, using default font")
except Exception as e:
    print(f"Error registering Persian font: {e}")
    print("Using default font for Persian text")


def format_persian_text(text):
    """Format Persian text for proper display in PDF"""
    if not text:
        return '-'
    try:
        # Convert to string first
        text_str = str(text)
        
        # Check if text contains Arabic/Persian characters
        arabic_chars = any('\u0600' <= char <= '\u06FF' or '\u0750' <= char <= '\u077F' for char in text_str)
        
        if arabic_chars:
            try:
                # Try reshaping with arabic_reshaper
                reshaped_text = arabic_reshaper.reshape(text_str)
                # Apply bidirectional algorithm for RTL text
                bidi_text = get_display(reshaped_text)
                return bidi_text
            except Exception as reshape_error:
                print(f"Reshape error for text '{text_str}': {reshape_error}")
                # If reshaping fails, try without reshaping
                try:
                    bidi_text = get_display(text_str)
                    return bidi_text
                except Exception as bidi_error:
                    print(f"Bidi error for text '{text_str}': {bidi_error}")
                    # Final fallback - return original text
                    return text_str
        else:
            # For non-Arabic/Persian text, return as is
            return text_str
    except Exception as e:
        print(f"Error formatting Persian text '{text}': {str(e)}")
        # Fallback to simple string conversion
        return str(text) if text else '-'

def to_persian_date(value=None, fmt='%Y/%m/%d'):
    """Convert date to Persian format for PDF"""
    persian_weekdays = {
        'Saturday': 'شنبه',
        'Sunday': 'یکشنبه',
        'Monday': 'دوشنبه',
        'Tuesday': 'سه‌شنبه',
        'Wednesday': 'چهارشنبه',
        'Thursday': 'پنجشنبه',
        'Friday': 'جمعه',
    }

    # If value is None, empty, or explicitly a null-like string
    if not value or str(value).lower() in ('none', 'null', ''):
        return '-'

    try:
        # Handle string input by parsing to datetime
        if isinstance(value, str):
            value = parser.parse(value)

        if isinstance(value, date) and not isinstance(value, datetime):
            # Date columns (e.g. exit dates) come as plain dates, not datetimes
            value = datetime(value.year, value.month, value.day)

        if isinstance(value, datetime):
            jalali = jdatetime.datetime.fromgregorian(datetime=value)
            date_str = jalali.strftime(fmt)

            # Replace English weekday with Persian
            for en, fa in persian_weekdays.items():
                date_str = date_str.replace(en, fa)

            return date_str

    except Exception as e:
        print(f"[to_persian_date] Error: {e}")

    return '-'

def generate_order_pdf(order_id: int) -> Tuple[bool, Dict[str, Any]]:
    """
    Generate a two-page PDF report for a specific order with the production form layout.
    Returns (success, response) where response contains either the PDF buffer or an error message.
    """
    try:
        print(f"Starting PDF generation for order {order_id}")
        
        # Get order details
        order = Order.query.get(order_id)
        if not order:
            print(f"Order {order_id} not found")
            return False, {"error": "Order not found"}
        
        print(f"Found order: {order.form_number}")
        
        # Get related data
        job_metrics = JobMetric.query.filter_by(order_id=order_id).all()
        machine_data = Machine.query.filter_by(order_id=order_id).all()
        production_steps = ProductionStepLog.query.filter_by(order_id=order_id).all()
        
        print(f"Found {len(job_metrics)} job metrics, {len(machine_data)} machine records, {len(production_steps)} production steps")
        
        # The order page (order information + files + فایل بافت) must fit on ONE A4 page; شاخص کار is on page 2.
        # It is laid out on a virtual page that is 1/scale times bigger than A4 and drawn scaled
        # down by `scale` (1 = no shrinking). With FIT_EVERYTHING_ON_ONE_PAGE the production page
        # (machine data, invoice, production steps) is squeezed onto the same page too.
        def build_story(scale, photo_h):
            story = []
            story.extend(generate_page_one_content(order, machine_data))
            story.extend(generate_files_section(order, customer_img_h=photo_h, img_w_factor=1 / scale))
            story.extend(generate_texture_section(order))
            story.extend(generate_order_info_section(order))
            second_page = generate_job_metrics_section(order, job_metrics) + generate_page_two_content(order, job_metrics, production_steps)
            if FIT_EVERYTHING_ON_ONE_PAGE:
                story.extend(second_page)
            if scale < 1:
                for flowable in story:
                    _stretch_table_widths(flowable, 1 / scale)
            if not FIT_EVERYTHING_ON_ONE_PAGE:
                story.extend([NextPageTemplate('plain_page'), PageBreak()])
                story.extend(second_page)
            return story

        frame_w = A4[0] - 3 * cm
        frame_h = A4[1] - 3 * cm

        def draw_border(canvas):
            canvas.saveState()
            canvas.setStrokeColor(black)
            canvas.setLineWidth(2)
            canvas.rect(1 * cm, 1 * cm, A4[0] - 2 * cm, A4[1] - 2 * cm)
            canvas.restoreState()

        def render(scale, photo_h):
            buffer = io.BytesIO()

            def draw_scaled_page(canvas, doc):
                draw_border(canvas)
                # Everything drawn after this point on this page is scaled down
                canvas.scale(scale, scale)

            def draw_plain_page(canvas, doc):
                draw_border(canvas)

            fit_template = PageTemplate(
                id='fit_page',
                frames=[Frame(1.5 * cm / scale, 1.5 * cm / scale, frame_w / scale, frame_h / scale, id='fit',
                              leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)],
                onPage=draw_scaled_page
            )
            plain_template = PageTemplate(
                id='plain_page',
                frames=[Frame(1.5 * cm, 1.5 * cm, frame_w, frame_h, id='plain',
                              leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)],
                onPage=draw_plain_page
            )
            doc = SimpleDocTemplate(buffer, pagesize=A4)
            doc.addPageTemplates([fit_template, plain_template])
            doc.build(build_story(scale, photo_h))
            return buffer, doc.page

        def order_page_flowables(scale, customer_img_h=None):
            """
            Only the flowables of the order page (what has to fit on the first page).
            customer_img_h=None leaves the customer photos out (used to measure the rest).
            """
            story = []
            story.extend(generate_page_one_content(order, machine_data))
            if customer_img_h is None:
                story.extend(generate_files_section(order, include_customer=False, img_w_factor=1 / scale))
            else:
                story.extend(generate_files_section(order, customer_img_h=customer_img_h, img_w_factor=1 / scale))
            story.extend(generate_texture_section(order))
            story.extend(generate_order_info_section(order))
            if FIT_EVERYTHING_ON_ONE_PAGE:
                story.extend(generate_job_metrics_section(order, job_metrics))
                story.extend(generate_page_two_content(order, job_metrics, production_steps))
            if scale < 1:
                for flowable in story:
                    _stretch_table_widths(flowable, 1 / scale)
            return story

        def measure(flowables, scale):
            return sum(f.wrap(frame_w / scale, 10000 * cm)[1] for f in flowables)

        # 1) Scale from the text part of the page only (the customer photos are sized afterwards)
        scale = 1.0
        for _ in range(5):
            heights = measure(order_page_flowables(scale), scale)
            if not heights or heights * scale <= frame_h:
                break  # fits at this scale
            scale = max(0.3, frame_h / heights)
        if scale < 1:
            scale = round(scale * 0.97, 3)  # small safety margin (paragraph spacing is not measured)

        # 2) The customer photos get all the room that is left on the page (big and clear)
        MAX_PHOTO_H, MIN_PHOTO_H = 14 * cm, 4 * cm
        photo_h = MIN_PHOTO_H
        if _files_groups(order):
            text_h = measure(order_page_flowables(scale), scale)
            room = frame_h / scale - text_h - 10
            photo_h = max(MIN_PHOTO_H, min(MAX_PHOTO_H, 5 * cm))
            for _ in range(4):
                with_photos = measure(order_page_flowables(scale, photo_h), scale)
                rows = max(1, _files_band_rows(order))
                photo_h = max(MIN_PHOTO_H, min(MAX_PHOTO_H, photo_h + (frame_h / scale - with_photos - 10) / rows))
            if frame_h / scale - measure(order_page_flowables(scale, photo_h), scale) < 0:
                # Even the smallest photos do not fit: shrink the whole page a little more
                heights = measure(order_page_flowables(scale, photo_h), scale)
                scale = round(max(0.3, frame_h / heights) * 0.97, 3)

        # Safety net: shrink a little more until the order page really is a single page
        expected_pages = 1 if FIT_EVERYTHING_ON_ONE_PAGE else 2
        pdf_buffer, pages = render(scale, photo_h)
        attempts = 0
        while pages > expected_pages and attempts < 8:
            photo_h = max(MIN_PHOTO_H, photo_h * 0.9)
            scale = round(scale * 0.96, 3)
            pdf_buffer, pages = render(scale, photo_h)
            attempts += 1
        print(f"PDF layout: scale {scale}, pages {pages}")
        pdf_buffer.seek(0)

        # Generate filename
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"سفارش_{order.form_number}_{timestamp}.pdf"
        
        print(f"PDF generated successfully: {filename}")
        return True, {
            "pdf_buffer": pdf_buffer,
            "filename": filename
        }
        
    except Exception as e:
        print(f"Error generating PDF: {str(e)}")
        traceback.print_exc()
        return False, {"error": f"Failed to generate PDF: {str(e)}"}

def _norm_option(value):
    """Normalize a stored option value so 'چسب دوطرفه' / ' چسب دو طرفه ' / ك vs ک compare equal."""
    text = str(value or '').strip().lower()
    for ch in ('\u200c', ' ', '\u200f', '\u200e'):
        text = text.replace(ch, '')
    return text.replace('ي', 'ی').replace('ك', 'ک')


def _option_selected(option_value, stored):
    option = _norm_option(option_value)
    saved = _norm_option(stored)
    return bool(saved) and (saved == option or (len(option) >= 3 and option in saved))


# (label shown on the PDF, value saved by the order form). Same options as the order form.
AHAR_OPTIONS = [("نرم", "نرم"), ("متوسط", "متوسط"), ("خشک", "خشک"), ("بدون آهار", "بدون آهار")]
CUT_OPTIONS = [("تا از بغل", "تاازبغل"), ("تا از وسط", "تا از وسط"), ("دانه‌ای", "دانه"), ("لیزر", "لیزر"), ("برش یک طرف زیاد", "برش یک طرف زیاد")]
PRESS_OPTIONS = [("براق", "براق"), ("برجسته و براق - قالب جدید", "قالب جدید"), ("برجسته و براق - قالب تکراری", "قالب تکراری")]
GLUE_OPTIONS = [("چسب دوطرفه", "چسب دوطرفه"), ("چسب حرارتی", "چسب حرارتی")]


def _stretch_table_widths(flowable, factor):
    """Multiply the fixed column widths of a table (and of tables inside its cells) by factor."""
    if isinstance(flowable, Table):
        arg_w = getattr(flowable, '_argW', None)
        if arg_w:
            flowable._argW = [w * factor if isinstance(w, (int, float)) else w for w in arg_w]
        for row in getattr(flowable, '_cellvalues', []):
            for cell in row:
                for item in (cell if isinstance(cell, (list, tuple)) else [cell]):
                    _stretch_table_widths(item, factor)


# True: squeeze the whole report (also the production page) onto one A4 page; text gets very small.
# False: the order page is one A4 page, the production page (machine data, invoice, steps) stays page 2.
FIT_EVERYTHING_ON_ONE_PAGE = False

# Page one is drawn with larger text (the whole page is still scaled to fit one A4 sheet)
PAGE_ONE_FONT_BOOST = 1.25


def _fs(size):
    return round(size * PAGE_ONE_FONT_BOOST, 1)

# Rows of one فایل بافت table; when it is full the rows continue in a second table beside it
TEXTURE_ROWS_PER_TABLE = 10


def _thumb_cell(file_obj, caption_style, img_w=2.2*cm, img_h=2.2*cm):
    """A picture (images only) with the file name under it."""
    name = getattr(file_obj, 'original_filename', None) or getattr(file_obj, 'filename', '') or ''
    path = getattr(file_obj, 'file_path', None)
    safe_name = name.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
    caption = Paragraph(format_persian_text(safe_name), caption_style)
    cell = []
    if path and os.path.exists(path) and name.lower().rsplit('.', 1)[-1] in ('png', 'jpg', 'jpeg', 'gif', 'webp'):
        try:
            cell.append(Image(path, width=img_w, height=img_h, kind='proportional'))
        except Exception:
            pass
    cell.append(caption)
    return cell


def _files_groups(order):
    """The picture groups of the order, in reading order (right to left): customer photos, Corel, texture pictures."""
    design_files = list(getattr(order, 'design_files', []) or [])
    groups = [
        ("تصاویر مشتری", list(getattr(order, 'images', []) or []), 1),   # (title, files, column weight): equal columns
        ("فایل کرل", [f for f in design_files if f.kind == 'corel'], 1),
        ("عکس بافت", [f for f in design_files if f.kind == 'texture_image'], 1),
    ]
    return [g for g in groups if g[1]]


def _group_per_row(title, count, group_count):
    """
    Pictures side by side inside a column. The customer photos use 2 columns from 3 photos on
    so the column does not get too tall; the other groups stay one picture wide.
    """
    if title == "تصاویر مشتری" or group_count == 1:
        if count <= 2:
            return 1 if group_count > 1 or count == 1 else 2
        return 2
    return 1


def _files_band_rows(order):
    """How many pictures are stacked in the tallest column."""
    groups = _files_groups(order)
    if not groups:
        return 0
    return max(-(-len(files) // _group_per_row(title, len(files), len(groups))) for title, files, _ in groups)


def generate_files_section(order, customer_img_h=7.5 * cm, include_customer=True, img_w_factor=1.0):
    """
    The pictures of the order as columns side by side (right to left): customer photos, Corel files
    and texture pictures. Inside a column the pictures are stacked top to bottom, each with its file
    name under it. customer_img_h is the height box of every picture, img_w_factor (1 / page scale)
    widens the pictures, which are not stretched with the tables. include_customer=False leaves
    the whole band out (used to measure the rest of the page).
    """
    groups = _files_groups(order)
    if not groups or not include_customer:
        return []
    caption_style = ParagraphStyle('FileCaption', fontName='Vazir', fontSize=_fs(7), alignment=TA_CENTER, leading=_fs(9))
    bar_style = ParagraphStyle('FilesBar', fontName='Vazir', fontSize=_fs(10), alignment=TA_CENTER, textColor=white)
    total_w = A4[0] - 3 * cm
    weight_sum = sum(w for _, _, w in groups)
    pad = 6
    columns = []
    widths = []
    for title, files, weight in groups:
        col_w = total_w * weight / weight_sum
        inner_w = col_w - 2 * pad
        per_row = _group_per_row(title, len(files), len(groups))
        cell_w = inner_w / per_row
        bar = Table([[Paragraph(_escape(format_persian_text(title)), bar_style)]], colWidths=[inner_w])
        bar.setStyle(TableStyle([('BACKGROUND', (0,0), (-1,-1), grey),
                                 ('TOPPADDING', (0,0), (-1,-1), 2), ('BOTTOMPADDING', (0,0), (-1,-1), 2)]))
        rows = []
        for i in range(0, len(files), per_row):
            cells = [_thumb_cell(f, caption_style, (cell_w - 6) * img_w_factor, customer_img_h) for f in files[i:i + per_row]]
            cells += [''] * (per_row - len(cells))
            rows.append(list(reversed(cells)))  # RTL: the first file is on the right
        pics = Table(rows, colWidths=[cell_w] * per_row)
        pics.setStyle(TableStyle([
            ('VALIGN', (0,0), (-1,-1), 'TOP'), ('ALIGN', (0,0), (-1,-1), 'CENTER'),
            ('LEFTPADDING', (0,0), (-1,-1), 1), ('RIGHTPADDING', (0,0), (-1,-1), 1),
            ('TOPPADDING', (0,0), (-1,-1), 2), ('BOTTOMPADDING', (0,0), (-1,-1), 4),
        ]))
        columns.append([bar, Spacer(1, 3), pics])
        widths.append(col_w)
    # RTL: the first group is the right-most column
    band = Table([list(reversed(columns))], colWidths=list(reversed(widths)))
    band.setStyle(TableStyle([
        ('VALIGN', (0,0), (-1,-1), 'TOP'),
        ('LINEAFTER', (0,0), (-2,-1), 0.5, colors.lightgrey),
        ('LEFTPADDING', (0,0), (-1,-1), pad), ('RIGHTPADDING', (0,0), (-1,-1), pad),
        ('TOPPADDING', (0,0), (-1,-1), 2), ('BOTTOMPADDING', (0,0), (-1,-1), 2),
    ]))
    return [band, Spacer(1, 6)]


def generate_texture_section(order):
    """
    فایل بافت: tables with the columns سایزبندی and فایل (file names only).
    Each table is half the page wide; more rows than fit in one table continue in a table next to it.
    """
    try:
        rows = order.get_texture_rows()
    except Exception:
        rows = []
    if not rows:
        return []

    title_style = ParagraphStyle('TextureTitle', fontName='Vazir', fontSize=_fs(12), alignment=TA_RIGHT, spaceAfter=4)
    head_style = ParagraphStyle('TextureHead', fontName='Vazir', fontSize=_fs(9), alignment=TA_CENTER)
    cell_style = ParagraphStyle('TextureCell', fontName='Vazir', fontSize=_fs(8), alignment=TA_CENTER, leading=_fs(11))

    frame_w = A4[0] - 3 * cm
    gap = 0.4 * cm
    half = (frame_w - gap) / 2

    def build_table(chunk):
        data = [[Paragraph(format_persian_text('فایل'), head_style), Paragraph(format_persian_text('سایزبندی'), head_style)]]
        for row in chunk:
            names = '<br/>'.join(
                format_persian_text(f.get('original_filename') or f.get('filename') or '')
                .replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
                for f in row.get('files', [])
            )
            label = format_persian_text(row.get('row_label') or '-')
            data.append([Paragraph(names or '-', cell_style), Paragraph(label, cell_style)])
        table = Table(data, colWidths=[half * 0.6, half * 0.4])
        table.setStyle(TableStyle([
            ('GRID', (0, 0), (-1, -1), 0.5, black),
            ('BACKGROUND', (0, 0), (-1, 0), colors.lightgrey),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('TOPPADDING', (0, 0), (-1, -1), 2),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 2),
        ]))
        return table

    tables = [build_table(rows[i:i + TEXTURE_ROWS_PER_TABLE]) for i in range(0, len(rows), TEXTURE_ROWS_PER_TABLE)]
    # RTL: the first table is on the right, the continuation on its left. Two tables per line.
    lines = []
    for i in range(0, len(tables), 2):
        pair = tables[i:i + 2]
        right = pair[0]
        left = pair[1] if len(pair) > 1 else ''
        lines.append([left, '', right])
    wrapper = Table(lines, colWidths=[half, gap, half])
    wrapper.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('LEFTPADDING', (0, 0), (-1, -1), 0), ('RIGHTPADDING', (0, 0), (-1, -1), 0),
        ('TOPPADDING', (0, 0), (-1, -1), 0), ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
    ]))
    return [
        Paragraph(format_persian_text('فایل بافت'), title_style),
        wrapper,
        Spacer(1, 8),
    ]


STATUS_LABELS = {
    'Pending': 'سفارش',
    'Design': 'طراحی',
    'In Progress': 'در حال تولید',
    'Completed': 'تکمیل شده',
    'Cancelled': 'لغو شده',
}


def _escape(text):
    return str(text).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def _persian_block(text, width=70):
    """Long text for a Paragraph: wrapped in logical order, every line shaped on its own (RTL)."""
    if not text or not str(text).strip():
        return '-'
    import textwrap
    lines = []
    for raw_line in str(text).splitlines() or ['']:
        lines.extend(textwrap.wrap(raw_line, width) or [''])
    return '<br/>'.join(_escape(format_persian_text(line)) if line else '' for line in lines)


def _section_title_table(title, content, frame_w):
    """A section like the cards of the order details: a dark title bar and the content under it."""
    title_style = ParagraphStyle('SectionBar', fontName='Vazir', fontSize=_fs(10), alignment=TA_RIGHT, textColor=white)
    bar = Table([[Paragraph(_escape(format_persian_text(title)), title_style)]], colWidths=[frame_w])
    bar.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), grey),
        ('TOPPADDING', (0,0), (-1,-1), 2), ('BOTTOMPADDING', (0,0), (-1,-1), 2),
        ('RIGHTPADDING', (0,0), (-1,-1), 6),
    ]))
    return [bar, content, Spacer(1, 6)]


def _label_value_grid(pairs, frame_w):
    """pairs: list of (label, value); two pairs per row, laid out right to left."""
    label_style = ParagraphStyle('GridLabel', fontName='Vazir', fontSize=_fs(9), alignment=TA_RIGHT, textColor=grey)
    value_style = ParagraphStyle('GridValue', fontName='Vazir', fontSize=_fs(10), alignment=TA_RIGHT, leading=_fs(13))
    rows = []
    for i in range(0, len(pairs), 2):
        row = []
        chunk = pairs[i:i + 2]
        # columns from left to right: value2, label2, value1, label1
        for label, value in reversed(chunk + [('', '')] * (2 - len(chunk))):
            row.append(Paragraph(_persian_block(value, 40), value_style))
            row.append(Paragraph(_escape(format_persian_text(label)) if label else '', label_style))
        rows.append(row)
    lw, vw = 3.4 * cm, frame_w / 2 - 3.4 * cm
    table = Table(rows, colWidths=[vw, lw, vw, lw])
    table.setStyle(TableStyle([
        ('BOX', (0,0), (-1,-1), 0.5, black),
        ('LINEBELOW', (0,0), (-1,-2), 0.25, colors.lightgrey),
        ('VALIGN', (0,0), (-1,-1), 'TOP'),
        ('TOPPADDING', (0,0), (-1,-1), 3), ('BOTTOMPADDING', (0,0), (-1,-1), 3),
        ('LEFTPADDING', (0,0), (-1,-1), 4), ('RIGHTPADDING', (0,0), (-1,-1), 4),
    ]))
    return table


def generate_page_one_content(order, machine_data):
    """
    The order page, in the same order and with the same sections as the order details preview:
    customer info, fabric & dimensions, sizing, print & finishing (only the chosen values),
    colors, notes. The design files and the order info follow (see build_story).
    """
    frame_w = A4[0] - 3 * cm
    story = []

    header_style = ParagraphStyle('Header', fontName='Vazir', fontSize=_fs(16), alignment=TA_CENTER, spaceAfter=6, spaceBefore=2)
    story.append(Paragraph(_escape(format_persian_text("به نام خدا")), header_style))

    # 1. Customer info
    form_date = to_persian_date(order.created_at) if order.created_at else '-'
    story.extend(_section_title_table("اطلاعات مشتری", _label_value_grid([
        ("نام مشتری", order.customer_name or '-'),
        ("شماره فرم", order.form_number or '-'),
        ("نام طرح", order.sketch_name or '-'),
        ("تاریخ فرم", form_date),
        ("اولویت", "دارد" if order.is_priority else "ندارد"),
        ("وضعیت", STATUS_LABELS.get(order.status, order.status or '-')),
        ("تاریخ خروج از دفتر", to_persian_date(order.exit_from_office_date)),
        ("تاریخ خروج از کارخانه", to_persian_date(order.exit_from_factory_date)),
    ], frame_w), frame_w))

    # 2. Fabric & dimensions
    story.extend(_section_title_table("ابعاد", _label_value_grid([
        ("تراکم", order.fabric_density or '-'),
        ("برش", order.fabric_cut or '-'),
        ("عرض", order.width or '-'),
        ("طول", order.height or '-'),
        ("تعداد", order.quantity or '-'),
        ("طول کل (متر)", order.total_length_meters or '-'),
    ], frame_w), frame_w))

    # 3. Sizing (only when the order has it): sizes across, quantities under them
    sizes = list(order.sizes) if order.has_sizing else []
    if sizes:
        cell_style = ParagraphStyle('SizeCell', fontName='Vazir', fontSize=_fs(9), alignment=TA_CENTER, leading=_fs(11))
        per_row = 10
        col_w = frame_w / (per_row + 1)
        data = []
        for start in range(0, len(sizes), per_row):
            chunk = sizes[start:start + per_row]
            pad = [''] * (per_row - len(chunk))
            labels = [Paragraph(_escape(format_persian_text(s.size_label or '-')), cell_style) for s in chunk]
            quantities = [Paragraph(_escape(str(s.quantity if s.quantity is not None else '-')), cell_style) for s in chunk]
            heading_labels = Paragraph(_escape(format_persian_text("سایزبندی")), cell_style)
            heading_quantities = Paragraph(_escape(format_persian_text("تعداد")), cell_style)
            # right to left: heading, then the sizes; the table is drawn left to right, so reverse
            data.append(list(reversed([heading_labels] + labels + pad)))
            data.append(list(reversed([heading_quantities] + quantities + pad)))
        table = Table(data, colWidths=[col_w] * (per_row + 1))
        table.setStyle(TableStyle([
            ('GRID', (0,0), (-1,-1), 0.5, black),
            ('BACKGROUND', (-1,0), (-1,-1), colors.lightgrey),
            ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
            ('TOPPADDING', (0,0), (-1,-1), 2), ('BOTTOMPADDING', (0,0), (-1,-1), 2),
        ]))
        story.extend(_section_title_table("سایزبندی", table, frame_w))

    # 4. Print & finishing: a roll order only says "roll"; otherwise only the chosen values
    if order.is_roll is not False:
        story.extend(_section_title_table("خدمات", _label_value_grid([("نوع سفارش", "رول")], frame_w), frame_w))
    else:
        story.extend(_section_title_table("خدمات", _label_value_grid([
            ("نوع آهار", order.label_type or '-'),
            ("نوع برش", order.cut_type or '-'),
            ("نوع پرس", order.lamination_type or '-'),
            ("چسب", order.fusing_type or '-'),
        ], frame_w), frame_w))

    # 5. Colors (8 boxes)
    color_values = []
    for i in range(1, 9):
        value = OrderValue.query.filter_by(order_id=order.id, value_index=i).first()
        color_values.append(format_persian_text(value.value) if value and value.value else '-')
    cell_style = ParagraphStyle('ColorCell', fontName='Vazir', fontSize=_fs(9), alignment=TA_CENTER, leading=_fs(11))
    color_rows = [
        [Paragraph(str(i), cell_style) for i in range(8, 0, -1)],
        [Paragraph(_escape(v), cell_style) for v in reversed(color_values)],
    ]
    color_table = Table(color_rows, colWidths=[frame_w / 8] * 8)
    color_table.setStyle(TableStyle([
        ('GRID', (0,0), (-1,-1), 0.5, black),
        ('BACKGROUND', (0,0), (-1,0), colors.lightgrey),
        ('TOPPADDING', (0,0), (-1,-1), 2), ('BOTTOMPADDING', (0,0), (-1,-1), 2),
    ]))
    story.extend(_section_title_table("رنگ‌بندی", color_table, frame_w))

    # 6. Notes
    note_label = ParagraphStyle('NoteLabel', fontName='Vazir', fontSize=_fs(9), alignment=TA_RIGHT, textColor=grey)
    note_text = ParagraphStyle('NoteText', fontName='Vazir', fontSize=_fs(10), alignment=TA_RIGHT, leading=_fs(13))
    notes = [
        ("یادداشت‌های دفتر", order.office_notes),
        ("یادداشت مشتری به دفتر", order.customer_note_to_office),
    ]
    note_rows = [[Paragraph(_persian_block(text, 110), note_text), Paragraph(_escape(format_persian_text(label)), note_label)] for label, text in notes]
    notes_table = Table(note_rows, colWidths=[frame_w - 3.5 * cm, 3.5 * cm])
    notes_table.setStyle(TableStyle([
        ('BOX', (0,0), (-1,-1), 0.5, black),
        ('LINEBELOW', (0,0), (-1,-2), 0.25, colors.lightgrey),
        ('VALIGN', (0,0), (-1,-1), 'TOP'),
        ('TOPPADDING', (0,0), (-1,-1), 3), ('BOTTOMPADDING', (0,0), (-1,-1), 3),
        ('LEFTPADDING', (0,0), (-1,-1), 4), ('RIGHTPADDING', (0,0), (-1,-1), 4),
    ]))
    story.extend(_section_title_table("توضیحات", notes_table, frame_w))

    return story


def generate_order_info_section(order):
    """اطلاعات سفارش: who created the order and when (last block of the order page)."""
    frame_w = A4[0] - 3 * cm
    creator = getattr(getattr(order, 'created_by_user', None), 'username', None) or '-'
    created_at = to_persian_date(order.created_at) if order.created_at else '-'
    return _section_title_table("اطلاعات سفارش", _label_value_grid([
        ("ایجاد شده توسط", creator),
        ("تاریخ ایجاد", created_at),
    ], frame_w), frame_w)


def generate_machine_table(machines):
    """Generate machine data table for a specific shift"""
    story = []
    
    # Machine data table headers
    machine_headers = ['نام کارگر', 'تعداد شروع', 'ساعت شروع', 'تعداد مانده', 'ساعت مانده']
    machine_data_rows = [machine_headers]
    
    for machine in machines:
        machine_data_rows.append([
            machine.worker_name or '-',
            str(machine.starting_quantity) if machine.starting_quantity else '-',
            machine.start_time.strftime('%H:%M') if machine.start_time else '-',
            str(machine.remaining_quantity) if machine.remaining_quantity else '-',
            machine.end_time.strftime('%H:%M') if machine.end_time else '-'
        ])
    
    if len(machine_data_rows) == 1:  # Only headers
        machine_data_rows.append(['-', '-', '-', '-', '-'])
    
    machine_table = Table(machine_data_rows, colWidths=[3*cm, 2.5*cm, 2.5*cm, 2.5*cm, 2.5*cm])
    machine_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), grey),
        ('TEXTCOLOR', (0, 0), (-1, 0), white),
        ('ALIGN', (0, 0), (-1, -1), 'RIGHT'),
        ('FONTNAME', (0, 0), (-1, -1), 'Vazir'),
        ('FONTSIZE', (0, 0), (-1, -1), 9),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
        ('GRID', (0, 0), (-1, -1), 1, black),
        ('DIRECTION', (0, 0), (-1, -1), 'RTL')
    ]))
    story.append(machine_table)
    
    return story

def generate_job_metrics_section(order, job_metrics):
    """Generate شاخص کار section (top of page 2)"""
    story = []
    
    # Add thick solid line above شاخص کار
    line_table = Table([['']], colWidths=[16*cm], rowHeights=[0.2*cm])
    line_table.setStyle(TableStyle([
        ('LINEBELOW', (0,0), (0,0), 3, black),  # Thick solid line
    ]))
    story.append(line_table)
    story.append(Spacer(1, 4))
    
    # Job Metrics Tables - 5 tables next to each other
    story.append(Paragraph(format_persian_text("شاخص کار"), ParagraphStyle(
        'SectionTitle',
        parent=getSampleStyleSheet()['Heading2'],
        fontName='Vazir',
        fontSize=12,
        alignment=TA_RIGHT,
        spaceAfter=5
    )))
    
    # Create 5 tables: 3 with تعداد بسته/مقدار بسته and 2 with تعداد رول/متراژ
    tables = []
    
    # First 3 tables: تعداد بسته and مقدار بسته
    for i in range(3):
        headers = [format_persian_text('تعداد بسته'), format_persian_text('مقدار بسته')]
        table_data = [headers]
        
        # Add 3 rows of data
        if job_metrics and len(job_metrics) > i:
            metric = job_metrics[i]
            table_data.append([
                str(metric.package_count) if metric.package_count else '-',
                str(metric.package_value) if metric.package_value else '-'
            ])
        else:
            table_data.append(['-', '-'])
        
        # Add 2 more empty rows
        for j in range(2):
            table_data.append(['-', '-'])
        
        table = Table(table_data, colWidths=[1.5*cm, 1.5*cm])
        table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), grey),
            ('TEXTCOLOR', (0, 0), (-1, 0), white),
            ('ALIGN', (0, 0), (-1, -1), 'RIGHT'),
            ('FONTNAME', (0, 0), (-1, -1), 'Vazir'),
            ('FONTSIZE', (0, 0), (-1, -1), 8),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
            ('GRID', (0, 0), (-1, -1), 0.5, black),
            ('DIRECTION', (0, 0), (-1, -1), 'RTL')
        ]))
        tables.append(table)
    
    # Last 2 tables: تعداد رول and متراژ
    for i in range(2):
        headers = [format_persian_text('تعداد رول'), format_persian_text('متراژ')]
        table_data = [headers]
        
        # Add 3 rows of data
        if job_metrics and len(job_metrics) > i:
            metric = job_metrics[i]
            table_data.append([
                str(metric.roll_count) if metric.roll_count else '-',
                str(metric.meterage) if metric.meterage else '-'
            ])
        else:
            table_data.append(['-', '-'])
        
        # Add 2 more empty rows
        for j in range(2):
            table_data.append(['-', '-'])
        
        table = Table(table_data, colWidths=[1.5*cm, 1.5*cm])
        table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), grey),
            ('TEXTCOLOR', (0, 0), (-1, 0), white),
            ('ALIGN', (0, 0), (-1, -1), 'RIGHT'),
            ('FONTNAME', (0, 0), (-1, -1), 'Vazir'),
            ('FONTSIZE', (0, 0), (-1, -1), 8),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
            ('GRID', (0, 0), (-1, -1), 0.5, black),
            ('DIRECTION', (0, 0), (-1, -1), 'RTL')
        ]))
        tables.append(table)
    
    # Combine all 5 tables horizontally with spacing
    combined_tables = Table([tables], colWidths=[3*cm, 3*cm, 3*cm, 3*cm, 3*cm])
    combined_tables.setStyle(TableStyle([
        ('VALIGN', (0,0), (4,0), 'TOP'),
        ('LEFTPADDING', (0,0), (4,0), 2),
        ('RIGHTPADDING', (0,0), (4,0), 2),
    ]))
    story.append(combined_tables)
    
    return story

def generate_page_two_content(order, job_metrics, production_steps):
    """Generate content for page 2: Machine data section"""
    story = []
    
    # Machine Data Section - Two tables side by side
    story.append(Paragraph(format_persian_text(" ماشین"), ParagraphStyle(
        'SectionTitle',
        parent=getSampleStyleSheet()['Heading2'],
        fontName='Vazir',
        fontSize=12,
        alignment=TA_RIGHT,
        spaceAfter=5
    )))
    
    # Get machine data for this order
    from src.production.models import Machine
    machine_data = Machine.query.filter_by(order_id=order.id).all()
    
    # Separate data by shift type
    day_shift_data = []
    night_shift_data = []
    
    if machine_data:
        for machine in machine_data:
            if machine.shift_type and 'day' in machine.shift_type.value.lower():
                day_shift_data.append(machine)
            elif machine.shift_type and 'night' in machine.shift_type.value.lower():
                night_shift_data.append(machine)
    
    # Create table headers
    headers = [
        format_persian_text('تعداد شروع'),
        format_persian_text('ساعت شروع'),
        format_persian_text('تعداد مانده'),
        format_persian_text('ساعت مانده'),
        format_persian_text('نام کارگر')
    ]
    
    # Create بافت روز (Day Shift) table
    day_table_data = [headers]
    for i in range(7):  # 7 rows total
        if i < len(day_shift_data):
            machine = day_shift_data[i]
            day_table_data.append([
                str(machine.starting_quantity) if machine.starting_quantity else '-',
                machine.start_time.strftime('%H:%M') if machine.start_time else '-',
                str(machine.remaining_quantity) if machine.remaining_quantity else '-',
                machine.end_time.strftime('%H:%M') if machine.end_time else '-',
                format_persian_text(machine.worker_name or '-')
            ])
        else:
            day_table_data.append(['-', '-', '-', '-', '-'])
    
    day_table = Table(day_table_data, colWidths=[1.3*cm, 1.3*cm, 1.3*cm, 1.3*cm, 2.2*cm])
    day_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), grey),
        ('TEXTCOLOR', (0, 0), (-1, 0), white),
        ('ALIGN', (0, 0), (-1, -1), 'RIGHT'),
        ('FONTNAME', (0, 0), (-1, -1), 'Vazir'),
        ('FONTSIZE', (0, 0), (-1, -1), 6.5),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 2.5),
        ('TOPPADDING', (0, 0), (-1, -1), 2.5),
        ('GRID', (0, 0), (-1, -1), 0.5, black),
        ('DIRECTION', (0, 0), (-1, -1), 'RTL')
    ]))
    
    # Create بافت شب (Night Shift) table
    night_table_data = [headers]
    for i in range(7):  # 7 rows total
        if i < len(night_shift_data):
            machine = night_shift_data[i]
            night_table_data.append([
                str(machine.starting_quantity) if machine.starting_quantity else '-',
                machine.start_time.strftime('%H:%M') if machine.start_time else '-',
                str(machine.remaining_quantity) if machine.remaining_quantity else '-',
                machine.end_time.strftime('%H:%M') if machine.end_time else '-',
                format_persian_text(machine.worker_name or '-')
            ])
        else:
            night_table_data.append(['-', '-', '-', '-', '-'])
    
    night_table = Table(night_table_data, colWidths=[1.3*cm, 1.3*cm, 1.3*cm, 1.3*cm, 2.2*cm])
    night_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), grey),
        ('TEXTCOLOR', (0, 0), (-1, 0), white),
        ('ALIGN', (0, 0), (-1, -1), 'RIGHT'),
        ('FONTNAME', (0, 0), (-1, -1), 'Vazir'),
        ('FONTSIZE', (0, 0), (-1, -1), 6.5),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 2.5),
        ('TOPPADDING', (0, 0), (-1, -1), 2.5),
        ('GRID', (0, 0), (-1, -1), 0.5, black),
        ('DIRECTION', (0, 0), (-1, -1), 'RTL')
    ]))
    
    # Add table titles
    day_title = Paragraph(format_persian_text("بافت روز"), ParagraphStyle(
        'TableTitle',
        fontName='Vazir',
        fontSize=10,
        alignment=TA_CENTER,
        spaceAfter=2
    ))
    night_title = Paragraph(format_persian_text("بافت شب"), ParagraphStyle(
        'TableTitle',
        fontName='Vazir',
        fontSize=10,
        alignment=TA_CENTER,
        spaceAfter=2
    ))
    
    # Combine titles and tables side by side with right alignment
    combined_machine_tables = Table([
        [day_title, night_title],
        [day_table, night_table]
    ], colWidths=[8*cm, 8*cm])
    combined_machine_tables.setStyle(TableStyle([
        ('VALIGN', (0,0), (1,1), 'TOP'),
        ('LEFTPADDING', (0,0), (1,1), 0),
        ('RIGHTPADDING', (0,0), (1,1), 0),
        ('ALIGN', (0,0), (1,1), 'RIGHT'),  # Right align the entire table
    ]))
    story.append(combined_machine_tables)
    story.append(Spacer(1, 8))
    
    # Add مدت زمان تولید (Production Duration) section
    production_duration_title = Paragraph(format_persian_text("مدت زمان تولید"), ParagraphStyle(
        'ProductionDurationTitle',
        fontName='Vazir',
        fontSize=12,
        alignment=TA_RIGHT,
        spaceAfter=4
    ))
    story.append(production_duration_title)
    
    # Create empty space for user content
    duration_content = order.production_duration or '-'
    duration_table = Table([[duration_content]], colWidths=[16*cm], rowHeights=[4*cm])
    duration_table.setStyle(TableStyle([
        ('FONTNAME', (0,0), (0,0), 'Vazir'),
        ('FONTSIZE', (0,0), (0,0), 10),
        ('ALIGN', (0,0), (0,0), 'RIGHT'),
        ('VALIGN', (0,0), (0,0), 'TOP'),
        ('BOX', (0,0), (-1,-1), 0.5, black),
        ('BOTTOMPADDING', (0,0), (0,0), 8),
        ('TOPPADDING', (0,0), (0,0), 8),
        ('LEFTPADDING', (0,0), (0,0), 8),
        ('RIGHTPADDING', (0,0), (0,0), 8),
        ('DIRECTION', (0,0), (0,0), 'RTL'),
    ]))
    story.append(duration_table)
    story.append(Spacer(1, 8))
    
    # Add صدور فاکتور (Invoice Issuance) section
    invoice_title = Paragraph(format_persian_text("صدور فاکتور"), ParagraphStyle(
        'InvoiceTitle',
        fontName='Vazir',
        fontSize=12,
        alignment=TA_RIGHT,
        spaceAfter=8
    ))
    story.append(invoice_title)
    story.append(Spacer(1, 6))
    
    # Get actual invoice data from database
    from src.invoice.models import Payment
    payments = Payment.query.filter_by(order_id=order.id).all()
    
    # Create invoice data table with fixed 2 rows
    invoice_headers = [
        format_persian_text('کارت اعتباری'),
        format_persian_text('تعداد'),
        format_persian_text('قیمت واحد'),
        format_persian_text('هزینه برش'),
        format_persian_text('تعداد برش'),
        format_persian_text('تعداد اهار'),
        format_persian_text('تعداد پیک'),
        format_persian_text('عرض'),
        format_persian_text('فی'),
        format_persian_text('شماره فاکتور')
    ]
    
    invoice_data = [invoice_headers]
    
    # Add data row (exactly 1 row)
    if payments:
        payment = payments[0]  # Use the first payment
        invoice_data.append([
            format_persian_text(payment.credit_card or '-'),
            str(payment.quantity) if payment.quantity else '-',
            str(payment.unit_price) if payment.unit_price else '-',
            str(payment.cutting_cost) if payment.cutting_cost else '-',
            str(payment.number_of_cuts) if payment.number_of_cuts else '-',
            str(payment.number_of_density) if payment.number_of_density else '-',
            str(payment.peak_quantity) if payment.peak_quantity else '-',
            str(payment.peak_width) if payment.peak_width else '-',
            str(payment.Fee) if payment.Fee else '-',
            format_persian_text(payment.invoice_number or '-')
        ])
    else:
        # Add empty row if no payment data
        invoice_data.append(['-', '-', '-', '-', '-', '-', '-', '-', '-', '-'])
    
    invoice_table = Table(invoice_data, colWidths=[3.5*cm, 1.3*cm, 1.8*cm, 1.3*cm, 1.3*cm, 1.3*cm, 1.3*cm, 1.3*cm, 1.3*cm, 2.2*cm])
    invoice_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), grey),
        ('TEXTCOLOR', (0, 0), (-1, 0), white),
        ('ALIGN', (0, 0), (-1, -1), 'RIGHT'),
        ('FONTNAME', (0, 0), (-1, -1), 'Vazir'),
        ('FONTSIZE', (0, 0), (-1, -1), 7),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 3),
        ('TOPPADDING', (0, 0), (-1, -1), 3),
        ('GRID', (0, 0), (-1, -1), 0.5, black),
        ('DIRECTION', (0, 0), (-1, -1), 'RTL')
    ]))
    story.append(invoice_table)
    story.append(Spacer(1, 8))
    
    # Add مراحل تولید (Production Steps) section
    production_steps_title = Paragraph(format_persian_text("مراحل تولید"), ParagraphStyle(
        'ProductionStepsTitle',
        fontName='Vazir',
        fontSize=12,
        alignment=TA_RIGHT,
        spaceAfter=4
    ))
    story.append(production_steps_title)

    # Get production step data from database
    production_steps = ProductionStepLog.query.filter_by(order_id=order.id).all()

    # Map production steps to their Persian names
    step_mapping = {
        'mongane': 'منگنه',
        'ahar': 'آهار',
        'press': 'پرس',
        'bresh': 'برش'
    }

    # Table headers in Persian
    table_data = [[
        format_persian_text("امضاء"),
        format_persian_text("تعداد"),
        format_persian_text("تاریخ"),
        format_persian_text("کارگر"),
        format_persian_text("مرحله")
    ]]

    # Populate rows for each production step
    for step_name in ['mongane', 'ahar', 'press', 'bresh']:
        step_persian_name = step_mapping[step_name]
        
        step_data = next((step for step in production_steps if step.step_name.value == step_name), None)
        
        worker_name = step_data.worker_name if step_data and step_data.worker_name else '..............'
        date = str(step_data.date) if step_data and step_data.date else '..............'
        quantity = str(step_data.member_count) if step_data and step_data.member_count else '..............'
        signature = '✓' if step_data else '..............'
        
        # Reverse the data order to match headers
        table_data.append([
            format_persian_text(signature),
            format_persian_text(quantity),
            format_persian_text(date),
            format_persian_text(worker_name),
            format_persian_text(step_persian_name)
        ])
    # Create and style the table
    table = Table(table_data, colWidths=[60, 100, 100, 80, 60])
    table.setStyle(TableStyle([
        ('FONTNAME', (0, 0), (-1, -1), 'Vazir'),
        ('FONTSIZE', (0, 0), (-1, -1), 10),
        ('ALIGN', (0, 0), (-1, -1), 'RIGHT'),
        ('GRID', (0, 0), (-1, -1), 0.25, colors.black),
        ('BACKGROUND', (0, 0), (-1, 0), colors.whitesmoke),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
        ('TOPPADDING', (0, 0), (-1, -1), 6),
        ('RIGHTPADDING', (0, 0), (-1, -1), 6),
    ]))

    # Add to story
    story.append(table)

    
    return story