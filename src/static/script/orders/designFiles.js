// Design section files shared by the "new order" and "edit order" forms:
//   * Corel files   (فایل کرل): a button, images / .cdr files with a hover delete button and the
//                    file name beside each; texture pictures (عکس بافت) work the same way
//   * Texture table (فایل بافت): rows with a size label (سایزبندی) and a file cell; the cell opens
//     the file manager (.upt files only), shows only the file names, and a click on a name
//     downloads the file.
//
// mode 'create': files stay in the browser and are posted with the order form
//                (hidden inputs `corel_files` and `texture_files_<n>`).
// mode 'edit'  : the order already exists, so files are uploaded / deleted right away
//                (POST /orders/<id>/design-files, DELETE /orders/design-files/<id>).

const MAX_FILE_SIZE = 10 * 1024 * 1024;

function defaultOnError(message) {
    alert(message);
}

const MAX_LARGE_FILE_SIZE = 50 * 1024 * 1024; // .cdr / .upt files

const isImageName = name => /\.(png|jpe?g|gif|webp)$/i.test(name || '');

// Texture table: only .upt files
function isValidTextureFile(file, onError) {
    if (!/\.upt$/i.test(file.name || '')) {
        onError('فقط فایل upt در جدول بافت قابل آپلود است.');
        return false;
    }
    if (file.size > MAX_LARGE_FILE_SIZE) {
        onError('حجم هر فایل upt باید کمتر از ۵۰ مگابایت باشد.');
        return false;
    }
    return true;
}

// Corel files: images or .cdr files
function isValidCorelFile(file, onError) {
    if (/\.cdr$/i.test(file.name || '')) {
        if (file.size > MAX_LARGE_FILE_SIZE) {
            onError('حجم هر فایل cdr باید کمتر از ۵۰ مگابایت باشد.');
            return false;
        }
        return true;
    }
    if (!isImageName(file.name)) {
        onError('فقط عکس یا فایل cdr قابل آپلود است.');
        return false;
    }
    return isValidImage(file, onError);
}

function isValidImage(file, onError) {
    if (!file.type || !file.type.startsWith('image/')) {
        onError('فقط فایل تصویری قابل آپلود است.');
        return false;
    }
    if (file.size > MAX_FILE_SIZE) {
        onError('حجم هر عکس باید کمتر از ۱۰ مگابایت باشد.');
        return false;
    }
    return true;
}

async function uploadDesignFile(orderId, kind, file, rowIndex, rowLabel) {
    const formData = new FormData();
    formData.append('file', file);
    formData.append('kind', kind);
    if (rowIndex !== undefined && rowIndex !== null) formData.append('row_index', String(rowIndex));
    if (rowLabel) formData.append('row_label', rowLabel);
    const response = await fetch(`/orders/${orderId}/design-files`, { method: 'POST', body: formData });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.error || 'آپلود فایل ناموفق بود');
    // The upload can change the order's status / exit-from-office date automatically:
    // tell the edit form so its fields do not hold stale values that the next Save would write back.
    if (data.order) {
        document.dispatchEvent(new CustomEvent('design-order-updated', { detail: data.order }));
    }
    return data.file;
}

async function updateRowLabel(orderId, rowIndex, rowLabel) {
    const response = await fetch(`/orders/${orderId}/design-files/row-label`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json', 'Accept': 'application/json' },
        body: JSON.stringify({ row_index: Number(rowIndex), row_label: rowLabel }),
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.error || 'ذخیره ردیف ناموفق بود');
}

async function deleteDesignFile(fileId) {
    const response = await fetch(`/orders/design-files/${fileId}`, {
        method: 'DELETE',
        headers: { 'Accept': 'application/json' },
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.error || data.message || 'حذف فایل ناموفق بود');
}

// ---------------------------------------------------------------------------
// Corel files (kind 'corel': images or .cdr) and texture pictures (kind 'texture_image': images).
// Every uploaded file is shown as a small picture with its name beside it; the name opens the file
// (a .cdr file cannot be shown in the browser, so it is downloaded instead).
// ---------------------------------------------------------------------------
export function setupCorelFiles(options) {
    const kind = options.kind || 'corel';
    const validate = kind === 'corel' ? isValidCorelFile : isValidImage;
    const button = document.getElementById(options.buttonId);
    const picker = document.getElementById(options.pickerId);
    const preview = document.getElementById(options.previewId);
    const storedInput = options.storedInputId ? document.getElementById(options.storedInputId) : null;
    const mode = options.mode;
    const onError = options.onError || defaultOnError;
    if (!button || !picker || !preview || button.dataset.bound === '1') return null;
    if (mode === 'create' && !storedInput) return null;
    button.dataset.bound = '1';

    const selected = []; // create mode: files waiting for the form submit
    const blobUrls = [];

    function syncStoredInput() {
        const data = new DataTransfer();
        selected.forEach(file => data.items.add(file));
        storedInput.files = data.files;
    }

    function buildThumb(fileUrl, name, onRemove) {
        const item = document.createElement('div');
        item.className = 'design-file-item';
        const thumb = document.createElement('div');
        thumb.className = 'customer-photo-thumb';
        if (isImageName(name)) {
            const img = document.createElement('img');
            img.src = fileUrl;
            img.alt = name;
            thumb.appendChild(img);
        } else {
            const icon = document.createElement('div');
            icon.className = 'design-file-icon';
            icon.innerHTML = '<i class="fas fa-file"></i>';
            thumb.appendChild(icon);
        }
        const removeBtn = document.createElement('button');
        removeBtn.type = 'button';
        removeBtn.className = 'photo-delete';
        removeBtn.setAttribute('aria-label', 'حذف فایل');
        removeBtn.innerHTML = '<i class="fas fa-trash"></i>';
        removeBtn.addEventListener('click', () => onRemove(item, removeBtn));
        thumb.appendChild(removeBtn);
        const link = document.createElement('a');
        link.className = 'design-file-name';
        link.href = fileUrl;
        link.target = '_blank';
        link.rel = 'noopener';
        link.title = name;
        link.textContent = name;
        if (!isImageName(name)) link.setAttribute('download', name);
        item.appendChild(thumb);
        item.appendChild(link);
        return item;
    }

    function renderSelected() {
        blobUrls.forEach(url => URL.revokeObjectURL(url));
        blobUrls.length = 0;
        preview.innerHTML = '';
        selected.forEach(file => {
            const url = URL.createObjectURL(file);
            blobUrls.push(url);
            preview.appendChild(buildThumb(url, file.name, () => {
                selected.splice(selected.indexOf(file), 1);
                syncStoredInput();
                renderSelected();
            }));
        });
    }

    function appendSaved(file) {
        if (!file || !file.id) return;
        preview.appendChild(buildThumb(`/orders/design-files/${file.id}`, file.original_filename || '', async (thumb, removeBtn) => {
            removeBtn.disabled = true;
            try {
                await deleteDesignFile(file.id);
                thumb.remove();
            } catch (error) {
                removeBtn.disabled = false;
                onError(error.message);
            }
        }));
    }

    button.addEventListener('click', () => picker.click());

    picker.addEventListener('change', async () => {
        const files = Array.from(picker.files || []);
        picker.value = '';
        for (const file of files) {
            if (!validate(file, onError)) continue;
            if (mode === 'create') {
                selected.push(file);
            } else {
                const orderId = options.getOrderId();
                if (!orderId) continue;
                try {
                    appendSaved(await uploadDesignFile(orderId, kind, file));
                } catch (error) {
                    onError(error.message);
                }
            }
        }
        if (mode === 'create') {
            syncStoredInput();
            renderSelected();
        }
    });

    return {
        // edit mode: show the files already saved for the order
        load(files) {
            preview.innerHTML = '';
            (files || []).forEach(appendSaved);
        },
        reset() {
            selected.length = 0;
            picker.value = '';
            if (storedInput) syncStoredInput();
            blobUrls.forEach(url => URL.revokeObjectURL(url));
            blobUrls.length = 0;
            preview.innerHTML = '';
        },
    };
}

// ---------------------------------------------------------------------------
// Texture (بافت) table
// ---------------------------------------------------------------------------
export function setupTextureTable(options) {
    const body = document.getElementById(options.bodyId);
    const addBtn = document.getElementById(options.addBtnId);
    const mode = options.mode;
    const onError = options.onError || defaultOnError;
    if (!body || !addBtn || addBtn.dataset.bound === '1') return null;
    addBtn.dataset.bound = '1';

    let fieldSeq = 0; // create mode: unique number for the hidden input names (texture_files_<n>)
    const blobUrls = [];

    function nextRowIndex() {
        const indexes = Array.from(body.children).map(row => Number(row.dataset.rowIndex) || 0);
        return (indexes.length ? Math.max(...indexes) : 0) + 1;
    }

    function updateHint(row) {
        const hasFiles = row.querySelector('.texture-file-chip') !== null;
        row.querySelector('.texture-hint').textContent = hasFiles ? 'افزودن فایل' : 'برای انتخاب فایل کلیک کنید';
    }

    function buildChip(name, href, onRemove) {
        const chip = document.createElement('span');
        chip.className = 'texture-file-chip';
        const link = document.createElement('a');
        link.href = href;
        link.target = '_blank';
        link.rel = 'noopener';
        link.title = name;
        link.textContent = name;
        const removeBtn = document.createElement('button');
        removeBtn.type = 'button';
        removeBtn.className = 'texture-file-remove';
        removeBtn.setAttribute('aria-label', 'حذف فایل');
        removeBtn.innerHTML = '&times;';
        removeBtn.addEventListener('click', event => {
            event.stopPropagation();
            onRemove(chip, removeBtn);
        });
        chip.appendChild(link);
        chip.appendChild(removeBtn);
        return chip;
    }

    function addRow(rowIndex, savedFiles, rowLabel) {
        fieldSeq += 1;
        const row = document.createElement('tr');
        row.dataset.rowIndex = String(rowIndex);
        row._files = []; // create mode: File objects of this row
        // create mode: the label is posted with the form as texture_label_<n> (same <n> as the files)
        // edit mode: posted with the edit form as texture_label_<row_index>, so Save always stores it
        const labelName = ` name="texture_label_${mode === 'create' ? fieldSeq : rowIndex}"`;
        const storedField = mode === 'create'
            ? `<input type="file" class="d-none texture-stored" name="texture_files_${fieldSeq}" multiple>`
            : '';
        row.innerHTML = `
            <td style="width: 110px;">
                <input type="text" class="form-control form-control-sm text-center texture-row-label"
                       maxlength="100" placeholder="سایزبندی" aria-label="سایزبندی"${labelName}>
            </td>
            <td class="texture-file-cell" tabindex="0" role="button" aria-label="انتخاب فایل">
                <span class="texture-files"></span>
                <span class="texture-hint text-muted small"></span>
                <input type="file" class="d-none texture-picker" accept=".upt" multiple>
                ${storedField}
            </td>
            <td class="text-center" style="width: 56px;">
                <button type="button" class="btn btn-outline-danger btn-sm texture-remove-row" aria-label="حذف ردیف">
                    <i class="fas fa-trash"></i>
                </button>
            </td>
        `;
        const cell = row.querySelector('.texture-file-cell');
        const filesBox = row.querySelector('.texture-files');
        const picker = row.querySelector('.texture-picker');
        const stored = row.querySelector('.texture-stored');
        const labelInput = row.querySelector('.texture-row-label');
        labelInput.value = rowLabel || '';
        row._savedLabel = labelInput.value;

        // edit mode: a changed label is saved right away (when the row already has saved files)
        labelInput.addEventListener('change', async () => {
            if (mode !== 'edit') return;
            if (!filesBox.querySelector('.texture-file-chip[data-file-id]')) return; // sent with the next upload
            const orderId = options.getOrderId();
            if (!orderId) return;
            try {
                await updateRowLabel(orderId, row.dataset.rowIndex, labelInput.value);
                row._savedLabel = labelInput.value;
            } catch (error) {
                onError(error.message);
            }
        });

        function syncStored() {
            if (!stored) return;
            const data = new DataTransfer();
            row._files.forEach(file => data.items.add(file));
            stored.files = data.files;
        }

        function addSavedChip(file) {
            const chip = buildChip(file.original_filename || '', `/orders/design-files/${file.id}`, async (chipEl, removeBtn) => {
                removeBtn.disabled = true;
                try {
                    await deleteDesignFile(file.id);
                    chipEl.remove();
                    updateHint(row);
                } catch (error) {
                    removeBtn.disabled = false;
                    onError(error.message);
                }
            });
            chip.dataset.fileId = String(file.id);
            filesBox.appendChild(chip);
        }

        function addLocalChip(file) {
            const url = URL.createObjectURL(file);
            blobUrls.push(url);
            const chip = buildChip(file.name, url, chipEl => {
                row._files.splice(row._files.indexOf(file), 1);
                syncStored();
                chipEl.remove();
                updateHint(row);
            });
            filesBox.appendChild(chip);
        }

        // Click on the cell (but not on a file name) opens the file manager
        cell.addEventListener('click', event => {
            if (event.target.closest('.texture-file-chip')) return;
            picker.click();
        });
        cell.addEventListener('keydown', event => {
            if (event.target !== cell) return;
            if (event.key === 'Enter' || event.key === ' ') {
                event.preventDefault();
                picker.click();
            }
        });
        picker.addEventListener('click', event => event.stopPropagation());

        picker.addEventListener('change', async () => {
            const files = Array.from(picker.files || []);
            picker.value = '';
            for (const file of files) {
                if (!isValidTextureFile(file, onError)) continue;
                if (mode === 'create') {
                    row._files.push(file);
                    addLocalChip(file);
                } else {
                    const orderId = options.getOrderId();
                    if (!orderId) continue;
                    try {
                        addSavedChip(await uploadDesignFile(orderId, 'texture', file, row.dataset.rowIndex, labelInput.value));
                    } catch (error) {
                        onError(error.message);
                    }
                }
            }
            syncStored();
            updateHint(row);
        });

        // Delete the whole row
        row.querySelector('.texture-remove-row').addEventListener('click', async event => {
            const removeBtn = event.currentTarget;
            const savedChips = Array.from(filesBox.querySelectorAll('.texture-file-chip[data-file-id]'));
            if (mode === 'edit' && savedChips.length > 0) {
                if (!confirm('این ردیف و فایل‌های آن حذف شود؟')) return;
                removeBtn.disabled = true;
                try {
                    for (const chip of savedChips) {
                        await deleteDesignFile(chip.dataset.fileId);
                        chip.remove();
                    }
                } catch (error) {
                    removeBtn.disabled = false;
                    updateHint(row);
                    onError(error.message);
                    return;
                }
            }
            row.remove();
            // The table always keeps one row to start from
            if (body.children.length === 0) addRow(nextRowIndex());
        });

        body.appendChild(row);
        (savedFiles || []).forEach(addSavedChip);
        updateHint(row);
        return row;
    }

    function clearRows() {
        blobUrls.forEach(url => URL.revokeObjectURL(url));
        blobUrls.length = 0;
        body.innerHTML = '';
    }

    addBtn.addEventListener('click', () => {
        const row = addRow(nextRowIndex());
        row.querySelector('.texture-file-cell').focus();
    });

    addRow(1); // default row

    return {
        // edit mode: rows = order.texture_rows -> [{row_index, files: [{id, original_filename}]}]
        load(rows) {
            clearRows();
            (rows || []).forEach(item => addRow(item.row_index, item.files, item.row_label));
            if (body.children.length === 0) addRow(1);
        },
        reset() {
            clearRows();
            addRow(1);
        },
    };
}
