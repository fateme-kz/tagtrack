import { setupSizingTable } from './sizing.js';
import { setupRollSwitch } from './roll.js';
import { setupCustomNumericSelect } from './customNumericSelect.js';

document.addEventListener('DOMContentLoaded', function() {
    // Add file row functionality for create order modal
    const addFileRowBtn = document.getElementById('addFileRowBtn');
    if (addFileRowBtn) {
        addFileRowBtn.addEventListener('click', function() {
            const tbody = document.getElementById('filesTableBody');
            const newRow = document.createElement('tr');
            newRow.innerHTML = `
                <td><input type="text" class="form-control form-control-sm" name="file_display_names[]"></td>
                <td><input type="text" class="form-control form-control-sm" name="order_files[]"></td>
            `;
            tbody.appendChild(newRow);
        });
    }

    // Tab navigation functionality
    const nextTabBtn = document.getElementById('nextTab');
    const prevTabBtn = document.getElementById('prevTab');
    const tabButtons = document.querySelectorAll('#orderFormTabs .nav-link');
    const tabPanes = document.querySelectorAll('#orderFormTabContent .tab-pane');
    const progressBar = document.getElementById('formProgress');

    let currentTabIndex = 0;

    // Function to update progress bar
    function updateProgress() {
        const progress = ((currentTabIndex + 1) / tabButtons.length) * 100;
        progressBar.style.width = progress + '%';
    }

    // Function to show specific tab
    function showTab(index) {
        // Hide all tabs
        tabPanes.forEach(pane => {
            pane.classList.remove('show', 'active');
        });
        tabButtons.forEach(btn => {
            btn.classList.remove('active');
        });

        // Show specific tab
        if (index >= 0 && index < tabButtons.length) {
            tabPanes[index].classList.add('show', 'active');
            tabButtons[index].classList.add('active');
            currentTabIndex = index;
            updateProgress();
        }

        // Update button states
        prevTabBtn.disabled = currentTabIndex === 0;
        nextTabBtn.disabled = currentTabIndex === tabButtons.length - 1;
    }

    // Next button click handler
    if (nextTabBtn) {
        nextTabBtn.addEventListener('click', function() {
            if (currentTabIndex < tabButtons.length - 1) {
                showTab(currentTabIndex + 1);
            }
        });
    }

    // Previous button click handler
    if (prevTabBtn) {
        prevTabBtn.addEventListener('click', function() {
            if (currentTabIndex > 0) {
                showTab(currentTabIndex - 1);
            }
        });
    }

    // Tab button click handlers
    tabButtons.forEach((button, index) => {
        button.addEventListener('click', function() {
            showTab(index);
        });
    });

    // Initialize progress bar
    updateProgress();

    // Populate form number and created date when modal opens
    $('#createOrderModal').on('show.bs.modal', function() {
        // Get current Jalali date for created_at
        const now = new Date();
        document.getElementById('created_at').value = convertToJalali(now);
        
        // Empty order table: user types the first number. Otherwise show the next automatic number.
        const formNumberInput = document.getElementById('form_number');
        const formNumberLabel = document.getElementById('form_number_label');
        fetch('/orders/next-form-number')
            .then(response => response.json())
            .then(data => {
                if (data.success && data.manual_required) {
                    formNumberInput.disabled = false;
                    formNumberInput.required = true;
                    formNumberInput.value = '';
                    if (formNumberLabel) formNumberLabel.textContent = 'شماره فرم (دستی)';
                } else if (data.success) {
                    formNumberInput.disabled = true;
                    formNumberInput.required = false;
                    formNumberInput.value = data.next_form_number;
                    if (formNumberLabel) formNumberLabel.textContent = 'شماره فرم (خودکار)';
                } else {
                    console.error('Failed to get next form number:', data.error);
                    formNumberInput.disabled = false;
                    formNumberInput.required = true;
                    formNumberInput.value = '';
                    if (formNumberLabel) formNumberLabel.textContent = 'شماره فرم';
                }
            })
            .catch(error => {
                console.error('Error fetching next form number:', error);
                formNumberInput.disabled = false;
                formNumberInput.required = true;
                formNumberInput.value = '';
                if (formNumberLabel) formNumberLabel.textContent = 'شماره فرم';
            });
    });

    // Handle form submission to ensure form number is not sent and convert Jalali dates
    $('#createOrderForm').on('submit', function(e) {
        // A disabled form number is the automatic preview and is not submitted.
        // An enabled field is the first manual number and must be sent.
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
    });

    // JalaliDatePicker will be automatically initialized for all inputs with data-jdp attribute

    // Calculate cut functionality (the existing formula remains unchanged).
    function calculateCut() {
        const heightSelect = document.getElementById('height');
        const heightValue = heightSelect.value === '__other__'
            ? document.getElementById('height_custom').value
            : heightSelect.value;
        const height = parseFloat(heightValue) || 0;
        const cut = height + 1.6;
        document.getElementById('fabric_cut').value = cut.toFixed(2);
    }
    const heightInput = document.getElementById('height');
    if (heightInput) {
        heightInput.addEventListener('change', calculateCut);
        calculateCut();
    }

    // Dropdown functionality for lamination
    const dropdownButton = document.getElementById("laminationDropdown");
    const hiddenInput = document.getElementById("lamination_type");
    const editHiddenInput = document.getElementById("edit_lamination_type");
    if (dropdownButton && hiddenInput || editHiddenInput) {
        document.querySelectorAll(".dropdown-item[data-value]").forEach(item => {
            item.addEventListener("click", function (e) {
                e.preventDefault();
                const value = this.getAttribute("data-value");
                dropdownButton.textContent = value;
                hiddenInput.value = value;
                editHiddenInput.value = value;
            });
        });
    }
});

export function initAddOrder() {
    // Add file row functionality for create order modal
    const addFileRowBtn = document.getElementById('addFileRowBtn');
    if (addFileRowBtn) {
        addFileRowBtn.addEventListener('click', function() {
            const tbody = document.getElementById('filesTableBody');
            const newRow = document.createElement('tr');
            newRow.innerHTML = `
                <td><input type="text" class="form-control form-control-sm" name="file_display_names[]"></td>
                <td><input type="text" class="form-control form-control-sm" name="order_files[]"></td>
            `;
            tbody.appendChild(newRow);
        });
    }

    // Tab navigation functionality
    const nextTabBtn = document.getElementById('nextTab');
    const prevTabBtn = document.getElementById('prevTab');
    const tabButtons = document.querySelectorAll('#orderFormTabs .nav-link');
    const tabPanes = document.querySelectorAll('#orderFormTabContent .tab-pane');
    const progressBar = document.getElementById('formProgress');

    let currentTabIndex = 0;

    // Function to update progress bar
    function updateProgress() {
        const progress = ((currentTabIndex + 1) / tabButtons.length) * 100;
        progressBar.style.width = progress + '%';
    }

    // Function to show specific tab
    function showTab(index) {
        // Hide all tabs
        tabPanes.forEach(pane => {
            pane.classList.remove('show', 'active');
        });
        tabButtons.forEach(btn => {
            btn.classList.remove('active');
        });

        // Show specific tab
        if (index >= 0 && index < tabButtons.length) {
            tabPanes[index].classList.add('show', 'active');
            tabButtons[index].classList.add('active');
            currentTabIndex = index;
            updateProgress();
        }

        // Update button states
        prevTabBtn.disabled = currentTabIndex === 0;
        nextTabBtn.disabled = currentTabIndex === tabButtons.length - 1;
    }

    // Next button click handler
    if (nextTabBtn) {
        nextTabBtn.addEventListener('click', function() {
            if (currentTabIndex < tabButtons.length - 1) {
                showTab(currentTabIndex + 1);
            }
        });
    }

    // Previous button click handler
    if (prevTabBtn) {
        prevTabBtn.addEventListener('click', function() {
            if (currentTabIndex > 0) {
                showTab(currentTabIndex - 1);
            }
        });
    }

    // Tab button click handlers
    tabButtons.forEach((button, index) => {
        button.addEventListener('click', function() {
            showTab(index);
        });
    });

    // Initialize progress bar
    updateProgress();

    // Populate form number and created date when modal opens
    $('#createOrderModal').on('show.bs.modal', function() {
        // Get current Jalali date for created_at
        const now = new Date();
        document.getElementById('created_at').value = convertToJalali(now);
        
        // Empty order table: user types the first number. Otherwise show the next automatic number.
        const formNumberInput = document.getElementById('form_number');
        const formNumberLabel = document.getElementById('form_number_label');
        fetch('/orders/next-form-number')
            .then(response => response.json())
            .then(data => {
                if (data.success && data.manual_required) {
                    formNumberInput.disabled = false;
                    formNumberInput.required = true;
                    formNumberInput.value = '';
                    if (formNumberLabel) formNumberLabel.textContent = 'شماره فرم (دستی)';
                } else if (data.success) {
                    formNumberInput.disabled = true;
                    formNumberInput.required = false;
                    formNumberInput.value = data.next_form_number;
                    if (formNumberLabel) formNumberLabel.textContent = 'شماره فرم (خودکار)';
                } else {
                    console.error('Failed to get next form number:', data.error);
                    formNumberInput.disabled = false;
                    formNumberInput.required = true;
                    formNumberInput.value = '';
                    if (formNumberLabel) formNumberLabel.textContent = 'شماره فرم';
                }
            })
            .catch(error => {
                console.error('Error fetching next form number:', error);
                formNumberInput.disabled = false;
                formNumberInput.required = true;
                formNumberInput.value = '';
                if (formNumberLabel) formNumberLabel.textContent = 'شماره فرم';
            });
    });

    // Handle form submission to ensure form number is not sent and convert Jalali dates
    $('#createOrderForm').on('submit', function(e) {
        // A disabled form number is the automatic preview and is not submitted.
        // An enabled field is the first manual number and must be sent.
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
    });

    // JalaliDatePicker will be automatically initialized for all inputs with data-jdp attribute

    // Custom numeric values for the first three design fields.
    const dimensionInputs = {
        density: setupCustomNumericSelect({ selectId: 'fabric_density', inputId: 'fabric_density_custom', fieldName: 'fabric_density' }),
        width: setupCustomNumericSelect({ selectId: 'width', inputId: 'width_custom', fieldName: 'width' }),
        height: setupCustomNumericSelect({ selectId: 'height', inputId: 'height_custom', fieldName: 'height' }),
    };

    // Calculate cut functionality (the existing formula remains unchanged).
    function calculateCut() {
        const height = parseFloat(dimensionInputs.height?.getValue() ?? document.getElementById('height').value) || 0;
        const cut = height + 1.6;
        document.getElementById('fabric_cut').value = cut.toFixed(2);
    }
    const heightInput = document.getElementById('height');
    if (heightInput) {
        heightInput.addEventListener('change', calculateCut);
        calculateCut();
    }

    // Dropdown functionality for lamination
function setupDropdown(dropdownButtonId, hiddenInputId) {
    const dropdownButton = document.getElementById(dropdownButtonId);
    const hiddenInput = document.getElementById(hiddenInputId);
    if (dropdownButton && hiddenInput) {
        document.querySelectorAll(`.dropdown-menu[aria-labelledby='${dropdownButtonId}'] .dropdown-item[data-value]`).forEach(item => {
            item.addEventListener("click", function (e) {
                e.preventDefault();
                const value = this.getAttribute("data-value");
                dropdownButton.textContent = value;
                hiddenInput.value = value;
            });
        });
    }
}

// Usage for Add Order Modal
setupDropdown("laminationDropdown", "lamination_type");

// Usage for Edit Order Modal
setupDropdown("editLaminationDropdown", "edit_lamination_type");

setupCustomerPhotoUpload();

    // Optional sizing table (checkbox + size/quantity rows)
    const sizing = setupSizingTable({
        checkboxId: 'createHasSizing',
        wrapperId: 'createSizingWrapper',
        bodyId: 'createSizingBody',
        addBtnId: 'createAddSizeRowBtn',
        labelName: 'size_labels[]',
        quantityName: 'size_quantities[]',
    });
    const createModalEl = document.getElementById('createOrderModal');
    if (sizing && createModalEl) {
        createModalEl.addEventListener('hidden.bs.modal', () => sizing.reset());
    }

    // Roll switch (default on). The print/finishing boxes show when it is switched off.
    const roll = setupRollSwitch({
        checkboxId: 'createIsRoll',
        detailsId: 'createRollDetails',
    });
    if (roll && createModalEl) {
        createModalEl.addEventListener('hidden.bs.modal', () => roll.reset());
    }
    if (createModalEl) {
        createModalEl.addEventListener('hidden.bs.modal', () => {
            Object.values(dimensionInputs).forEach(control => control?.reset());
            calculateCut();
        });
    }

    // Priority switch (default off)
    const priorityEl = document.getElementById('createIsPriority');
    if (priorityEl && createModalEl) {
        createModalEl.addEventListener('hidden.bs.modal', () => { priorityEl.checked = false; });
    }
}

function setupCustomerPhotoUpload() {
    const button = document.getElementById("uploadCustomerPhotoBtn");
    const picker = document.getElementById("customerPhotoPicker");
    const storedInput = document.getElementById("orderImages");
    const preview = document.getElementById("imagePreviewContainer");
    if (!button || !picker || !storedInput || !preview || button.dataset.bound === "1") return;
    button.dataset.bound = "1";

    const selectedPhotos = [];
    const previewUrls = [];

    function syncFiles() {
        const data = new DataTransfer();
        selectedPhotos.forEach((file) => data.items.add(file));
        storedInput.files = data.files;
    }

    function renderPhotos() {
        previewUrls.forEach((url) => URL.revokeObjectURL(url));
        previewUrls.length = 0;
        preview.innerHTML = "";
        selectedPhotos.forEach((file, index) => {
            const url = URL.createObjectURL(file);
            previewUrls.push(url);
            const thumb = document.createElement("div");
            thumb.className = "customer-photo-thumb";
            const img = document.createElement("img");
            img.src = url;
            img.alt = file.name;
            const removeBtn = document.createElement("button");
            removeBtn.type = "button";
            removeBtn.className = "photo-delete";
            removeBtn.setAttribute("aria-label", "حذف عکس");
            removeBtn.innerHTML = '<i class="fas fa-trash"></i>';
            removeBtn.addEventListener("click", function () {
                selectedPhotos.splice(index, 1);
                syncFiles();
                renderPhotos();
            });
            thumb.appendChild(img);
            thumb.appendChild(removeBtn);
            preview.appendChild(thumb);
        });
    }

    function clearPhotos() {
        selectedPhotos.length = 0;
        picker.value = "";
        syncFiles();
        renderPhotos();
    }

    button.addEventListener("click", function () {
        picker.click();
    });

    picker.addEventListener("change", function () {
        Array.from(picker.files || []).forEach((file) => {
            if (!file.type.startsWith("image/")) {
                alert("فقط فایل تصویری قابل آپلود است.");
                return;
            }
            if (file.size > 10 * 1024 * 1024) {
                alert("حجم هر عکس باید کمتر از ۱۰ مگابایت باشد.");
                return;
            }
            selectedPhotos.push(file);
        });
        picker.value = "";
        syncFiles();
        renderPhotos();
    });

    const createModal = document.getElementById("createOrderModal");
    if (createModal) {
        createModal.addEventListener("hidden.bs.modal", clearPhotos);
    }
}
