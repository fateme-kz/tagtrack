import { showAlert } from '../utils/alert.js';
import { setupSizingTable } from './sizing.js';
import { setupRollSwitch } from './roll.js';
import { setupCustomNumericSelect } from './customNumericSelect.js';



export function initEditOrder() {
    const editModal = new bootstrap.Modal(document.getElementById('editOrderModal'));
    const editForm = document.getElementById('editOrderForm');
    let currentOrderId = null;

    // Optional sizing table (checkbox + size/quantity rows)
    // Roll switch (default on). The print/finishing boxes show when it is switched off.
    const roll = setupRollSwitch({
        checkboxId: 'editIsRoll',
        detailsId: 'editRollDetails',
    });

    const dimensionInputs = {
        density: setupCustomNumericSelect({ selectId: 'edit_fabric_density', inputId: 'edit_fabric_density_custom', fieldName: 'fabric_density' }),
        width: setupCustomNumericSelect({ selectId: 'edit_width', inputId: 'edit_width_custom', fieldName: 'width' }),
        height: setupCustomNumericSelect({ selectId: 'edit_height', inputId: 'edit_height_custom', fieldName: 'height' }),
    };

    const sizing = setupSizingTable({
        checkboxId: 'editHasSizing',
        wrapperId: 'editSizingWrapper',
        bodyId: 'editSizingBody',
        addBtnId: 'editAddSizeRowBtn',
        labelName: 'edit-size_labels[]',
        quantityName: 'edit-size_quantities[]',
    });

    // Handle edit button click
    document.querySelectorAll('.edit-order-btn').forEach(button => {
        button.addEventListener('click', function() {
            currentOrderId = this.getAttribute('data-order-id');
            const editBtn = this;
            editBtn.disabled = true;
            const originalIcon = editBtn.innerHTML;
            editBtn.innerHTML = '<i class="fas fa-spinner fa-spin"></i>';
            fetch(`/orders/${currentOrderId}`)
                .then(response => {
                    if (!response.ok) {
                        return response.json().then(data => {
                            throw new Error(data.error || 'Failed to load order details');
                        });
                    }
                    return response.json();
                })
                .then(data => {
                    if (!data.order) throw new Error('Order data not found');
                    const order = data.order;                    document.getElementById('edit-form-number').textContent = `#${order.form_number}`;
                    document.getElementById('edit_form_number').value = order.form_number || '';
                    document.getElementById('edit_customer_name').value = order.customer_name || '';
                    document.getElementById('edit_sketch_name').value = order.sketch_name || '';
                    dimensionInputs.density?.setValue(order.fabric_density);
                    document.getElementById('edit_fabric_cut').value = order.fabric_cut || '';
                    dimensionInputs.width?.setValue(order.width);
                    dimensionInputs.height?.setValue(order.height);
                    ['edit_fabric_density', 'edit_width', 'edit_height'].forEach((id) => {
                        document.getElementById(id).dispatchEvent(new Event('change'));
                    });
                    document.getElementById('edit_quantity').value = order.quantity || '';
                    document.getElementById('edit_total_length_meters').value = order.total_length_meters || '';
                    document.getElementById('edit_fusing_type').value = order.fusing_type || '';
                    setDropdownValue('editLaminationDropdown', 'edit_lamination_type', order.lamination_type);
                    document.getElementById('edit_cut_type').value = order.cut_type || '';
                    document.getElementById('edit_label_type').value = order.label_type || '';
                    document.getElementById('edit_delivery_date').value = convertToJalali(order.delivery_date) || '';
                    document.getElementById('edit_exit_from_office_date').value = convertToJalali(order.exit_from_office_date) || '';
                    document.getElementById('edit_exit_from_factory_date').value = convertToJalali(order.exit_from_factory_date) || '';
                    document.getElementById('edit_status').value = order.status || 'Pending';
                    document.getElementById('edit_design_specification').value = order.design_specification || '';
                    document.getElementById('edit_office_notes').value = order.office_notes || '';
                    document.getElementById('edit_factory_notes').value = order.factory_notes || '';
                    document.getElementById('edit_customer_note_to_office').value = order.customer_note_to_office || '';
                    // Populate Order Values (مقادیر)
                    const valueInputs = document.querySelectorAll('input[name="edit-values[]"]');
                    if (order.values && Array.isArray(order.values)) {
                        valueInputs.forEach((input, idx) => {
                            input.value = order.values[idx] || '';
                        });
                    }
                    // Populate display name inputs for files
                    const fileRows = document.querySelectorAll('input[name="edit-file_display_names[]"]');
                    const fileNameInputs = document.querySelectorAll('input[name="edit-file_names[]"]');
                    const fileIdInputs = document.querySelectorAll('input[name="existing_file_ids[]"]');
                    const fileInfoSpans = document.querySelectorAll('.existing-file-info');
                    if (order.order_files && Array.isArray(order.order_files)) {
                        for (let i = 0; i < fileRows.length; i++) {
                            const file = order.order_files[i];
                            if (file) {
                                fileRows[i].value = file.display_name || '';
                                fileNameInputs[i].value = file.file_name || '';
                                fileIdInputs[i].value = file.id || '';
                                fileInfoSpans[i].innerHTML = '';
                            } else {
                                fileRows[i].value = '';
                                fileNameInputs[i].value = '';
                                fileIdInputs[i].value = '';
                                fileInfoSpans[i].innerHTML = '';
                            }
                        }
                    }
                    // Roll switch (the four print boxes above are filled before this)
                    if (roll) roll.load(order.is_roll);
                    // Populate the sizing table
                    if (sizing) sizing.load(order.has_sizing, order.sizes);
                    if (order.created_at) {
                        // Convert to Persian date format for display
                        document.getElementById('edit_created_at').value = convertToJalali(order.created_at.split('T')[0]);
                    } else {
                        document.getElementById('edit_created_at').value = '';
                    }
                    document.getElementById('editOrderForm').dataset.orderId = currentOrderId;
                    renderCustomerPhotos(order.images);
                    editForm.action = `/orders/${currentOrderId}`;
                    editModal.show();
                })
                .catch(error => {
                    showAlert('danger', `Error loading order details: ${error.message}`, document.querySelector('.container-fluid'));
                })
                .finally(() => {
                    editBtn.disabled = false;
                    editBtn.innerHTML = originalIcon;
                });
        });
    });

    // Handle form submission
    editForm.addEventListener('submit', function(e) {
        e.preventDefault();
        const submitBtn = this.querySelector('button[type="submit"]');
        submitBtn.disabled = true;
        submitBtn.innerHTML = '<i class="fas fa-spinner fa-spin me-2"></i>Saving...';

        // Convert Jalali dates to Gregorian before submission
        const dateInputs = this.querySelectorAll('input[data-jdp]');
        dateInputs.forEach(input => {
            if (input.value && input.value.includes('/')) {
                // Store the Jalali value for potential restoration
                input.setAttribute('data-jalali-value', input.value);
                // This is a Jalali date, convert to Gregorian
                const gregorianDate = convertToGregorian(input.value);
                input.value = gregorianDate;
            }
        });

        const displayInputs = this.querySelectorAll('input[name="edit-file_display_names[]"]');
        const fileIdInputs = this.querySelectorAll('input[name="existing_file_ids[]"]');
        const fileNameInputs = this.querySelectorAll('input[name="edit-file_names[]"]');

        displayInputs.forEach(input => {
            if (input.value === undefined || input.value === null) input.value = "";
        });
        fileNameInputs.forEach(input => {
            if (input.value === undefined || input.value === null) input.value = "";
        });
        fileIdInputs.forEach(input => {
            if (input.value === undefined || input.value === null) input.value = "";
        });

        const formData = new FormData(this); // This will now include all fields once

        fetch(this.action, {
            method: 'PATCH',
            body: formData
        })
        .then(async response => {
            const responseData = await response.json();
            if (!response.ok) {
                throw new Error(responseData.error || responseData.message || 'Failed to update order');
            }
            return responseData;
        })
        .then(data => {
            showAlert('success', 'Order updated successfully!', document.querySelector('.container-fluid'));
            editModal.hide();
            window.location.reload();
        })
        .catch(error => {
            showAlert('danger', `Error updating order: ${error.message}`, document.querySelector('.container-fluid'));
            // Restore Jalali values in case of error
            dateInputs.forEach(input => {
                const jalaliValue = input.getAttribute('data-jalali-value');
                if (jalaliValue) {
                    input.value = jalaliValue;
                }
            });
        })
        .finally(() => {
            submitBtn.disabled = false;
            submitBtn.innerHTML = '<i class="fas fa-save me-2"></i>Save Changes';
        });
    });

    // Reset form when modal is closed
    document.getElementById('editOrderModal').addEventListener('hidden.bs.modal', function () {
        currentOrderId = null;
        editForm.reset();
        Object.values(dimensionInputs).forEach(control => control?.reset());
        if (sizing) sizing.reset();
        if (roll) roll.reset();
        const picker = document.getElementById('editCustomerPhotoPicker');
        if (picker) picker.value = '';
        const previewContainer = document.getElementById('editImagePreviewContainer');
        if (previewContainer) previewContainer.innerHTML = '';
    });

    const uploadButton = document.getElementById('editUploadCustomerPhotoBtn');
    const photoPicker = document.getElementById('editCustomerPhotoPicker');
    if (uploadButton && photoPicker && uploadButton.dataset.bound !== '1') {
        uploadButton.dataset.bound = '1';
        uploadButton.addEventListener('click', function () {
            photoPicker.click();
        });
        photoPicker.addEventListener('change', async function () {
            const orderId = document.getElementById('editOrderForm').dataset.orderId;
            const files = Array.from(photoPicker.files || []);
            photoPicker.value = '';
            if (!orderId) return;
            for (const file of files) {
                if (!file.type.startsWith('image/')) {
                    alert('فقط فایل تصویری قابل آپلود است.');
                    continue;
                }
                if (file.size > 10 * 1024 * 1024) {
                    alert('حجم هر عکس باید کمتر از ۱۰ مگابایت باشد.');
                    continue;
                }
                const formData = new FormData();
                formData.append('file', file);
                try {
                    const response = await fetch(`/orders/${orderId}/images`, {
                        method: 'POST',
                        body: formData
                    });
                    const data = await response.json();
                    if (!response.ok) throw new Error(data.error || 'آپلود عکس ناموفق بود');
                    appendCustomerThumb(data.image);
                } catch (error) {
                    showAlert('danger', error.message, document.querySelector('.container-fluid'));
                }
            }
        });
    }

    function renderCustomerPhotos(images) {
        const preview = document.getElementById('editImagePreviewContainer');
        if (!preview) return;
        preview.innerHTML = '';
        (images || []).forEach(appendCustomerThumb);
    }

    function appendCustomerThumb(image) {
        const preview = document.getElementById('editImagePreviewContainer');
        if (!preview || !image || !image.id) return;
        const thumb = document.createElement('div');
        thumb.className = 'customer-photo-thumb';
        thumb.dataset.imageId = String(image.id);
        const img = document.createElement('img');
        img.src = `/orders/images/${image.id}`;
        img.alt = image.original_filename || 'عکس مشتری';
        const removeBtn = document.createElement('button');
        removeBtn.type = 'button';
        removeBtn.className = 'photo-delete';
        removeBtn.setAttribute('aria-label', 'حذف عکس');
        removeBtn.innerHTML = '<i class="fas fa-trash"></i>';
        removeBtn.addEventListener('click', function () {
            deleteCustomerPhoto(image.id, thumb, removeBtn);
        });
        thumb.appendChild(img);
        thumb.appendChild(removeBtn);
        preview.appendChild(thumb);
    }

    function deleteCustomerPhoto(imageId, thumb, removeBtn) {
        removeBtn.disabled = true;
        fetch(`/orders/images/${imageId}`, {
            method: 'DELETE',
            headers: { 'Accept': 'application/json' }
        })
        .then(async response => {
            const data = await response.json();
            if (!response.ok) throw new Error(data.error || data.message || 'حذف عکس ناموفق بود');
            thumb.remove();
        })
        .catch(error => {
            removeBtn.disabled = false;
            showAlert('danger', error.message, document.querySelector('.container-fluid'));
        });
    }

    function setDropdownValue(dropdownBtnId, hiddenInputId, value) {
        const btn = document.getElementById(dropdownBtnId);
        const input = document.getElementById(hiddenInputId);
        if (btn && input) {
            btn.textContent = value || "انتخاب کنید...";
            input.value = value || "";
        }
    }
}