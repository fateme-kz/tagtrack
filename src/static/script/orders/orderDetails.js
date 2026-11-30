// Texture (بافت) table: rows per half-page table before the rows continue in the next table
const TEXTURE_ROWS_PER_TABLE = 10;

export function initOrderDetails() {
    const detailModal = new bootstrap.Modal(document.getElementById('orderDetailsModal'));

    // Helper function to convert Gregorian date to Jalali format
    document.querySelectorAll('.view-details-btn').forEach(button => {
        button.addEventListener('click', function () {
            const orderId = this.getAttribute('data-order-id');
            fetch(`/orders/${orderId}`)
                .then(response => response.json())
                .then(data => {
                    const order = data.order;
                    // Helper function to safely set text content
                    function setTextContent(elementId, value) {
                        const element = document.getElementById(elementId);
                        if (element) {
                            element.textContent = value || '-';
                        } else {
                            console.warn(`Element not found: ${elementId}`);
                        }
                    }
                    // Update status badge and progress bar based on status
                    const statusElement = document.getElementById('detail-status');
                    const progressBar = document.getElementById('detail-status-progress');
                    let statusClass, progressWidth, statusIcon;
                    switch(order.status) {
                        case 'Completed':
                            statusClass = 'bg-success';
                            progressWidth = '100%';
                            statusIcon = '<i class="fas fa-check-circle me-1"></i>';
                            break;
                        case 'In Progress':
                            statusClass = 'bg-warning';
                            progressWidth = '60%';
                            statusIcon = '<i class="fas fa-spinner fa-spin me-1"></i>';
                            break;
                        default:
                            statusClass = 'bg-secondary';
                            progressWidth = '30%';
                            statusIcon = '<i class="fas fa-clock me-1"></i>';
                    }
                    if (statusElement) {
                        statusElement.className = `badge fs-6 px-4 py-2 mb-2 ${statusClass}`;
                        statusElement.innerHTML = `${statusIcon}${order.status || '-'}`;
                    }
                    if (progressBar) {
                        progressBar.className = `progress-bar ${statusClass}`;
                        progressBar.style.width = progressWidth;
                    }
                    // Update all modal fields using the safe setter function
                    setTextContent('detail-form-number', order.form_number);
                    setTextContent('detail-customer-name', order.customer_name);
                    setTextContent('detail-sketch-name', order.sketch_name);
                    setTextContent('detail-file-name', order.file_name);
                    setTextContent('detail-fabric-density', order.fabric_density);
                    setTextContent('detail-fabric-code', order.fabric_cut);
                    setTextContent('detail-width', order.width ? `${order.width} cm` : null);
                    setTextContent('detail-height', order.height ? `${order.height} cm` : null);
                    setTextContent('detail-quantity', order.quantity);
                    setTextContent('detail-total-length-meters', order.total_length_meters ? `${order.total_length_meters} m` : null);
                    setTextContent('detail-fusing-type', order.fusing_type);
                    setTextContent('detail-lamination-type', order.lamination_type);
                    setTextContent('detail-cut-type', order.cut_type);
                    setTextContent('detail-label-type', order.label_type);
                    setTextContent('detail-design-specification', order.design_specification);
                    setTextContent('detail-office-notes', order.office_notes);
                    setTextContent('detail-factory-notes', order.factory_notes);
                    setTextContent('detail-customer-note-to-office', order.customer_note_to_office);
                    const priorityEl = document.getElementById('detail-priority');
                    if (priorityEl) {
                        priorityEl.innerHTML = order.is_priority
                            ? '<span class="badge bg-danger"><i class="fas fa-exclamation-circle me-1"></i>اولویت</span>'
                            : '<span class="text-muted">-</span>';
                    }
                    document.getElementById('detail-exit-from-office-date').textContent = convertToJalali(order.exit_from_office_date);
                    document.getElementById('detail-exit-from-factory-date').textContent = convertToJalali(order.exit_from_factory_date);
                    document.getElementById('detail-created-at').textContent = order.created_at ? convertToJalali(order.created_at) : '';
                    setTextContent('detail-created-by-username', order.created_by_username);
                    // Roll orders have no print/finishing details; other orders show the four boxes
                    const isRoll = order.is_roll !== false;
                    const rollBadge = document.getElementById('detail-roll-badge');
                    const printFields = document.getElementById('detail-print-fields');
                    if (rollBadge) rollBadge.classList.toggle('d-none', !isRoll);
                    if (printFields) printFields.classList.toggle('d-none', isRoll);
                    // Sizing table (only for orders that have sizing)
                    const sizingSection = document.getElementById('detail-sizing-section');
                    const sizingBody = document.getElementById('detail-sizing-body');
                    if (sizingSection && sizingBody) {
                        sizingBody.innerHTML = '';
                        const sizes = order.has_sizing ? (order.sizes || []) : [];
                        sizes.forEach(size => {
                            const row = document.createElement('tr');
                            const labelCell = document.createElement('td');
                            labelCell.textContent = size.size_label || '-';
                            const qtyCell = document.createElement('td');
                            qtyCell.textContent = size.quantity ?? '-';
                            row.appendChild(labelCell);
                            row.appendChild(qtyCell);
                            sizingBody.appendChild(row);
                        });
                        sizingSection.classList.toggle('d-none', sizes.length === 0);
                    }
                    // Design files (Corel images + texture table); built with DOM nodes so names are never parsed as HTML
                    const designSection = document.getElementById('detail-design-files-section');
                    if (designSection) {
                        const corelFiles = Array.isArray(order.corel_files) ? order.corel_files : [];
                        const textureRows = Array.isArray(order.texture_rows) ? order.texture_rows : [];
                        const corelWrapper = document.getElementById('detail-corel-wrapper');
                        const corelBox = document.getElementById('detail-corel-container');
                        const textureImages = Array.isArray(order.texture_images) ? order.texture_images : [];
                        const textureImagesWrapper = document.getElementById('detail-texture-images-wrapper');
                        const textureImagesBox = document.getElementById('detail-texture-images-container');
                        const textureWrapper = document.getElementById('detail-texture-wrapper');
                        const textureTables = document.getElementById('detail-texture-tables');
                        const makeLink = (file) => {
                            const a = document.createElement('a');
                            a.href = `/orders/design-files/${file.id}`;
                            a.target = '_blank';
                            a.rel = 'noopener';
                            return a;
                        };
                        // A picture (or a file icon for .cdr) with the file name beside it; the name opens the file
                        const fillFileList = (box, files) => {
                            box.innerHTML = '';
                            files.forEach(file => {
                                const name = file.original_filename || file.filename || '';
                                const item = document.createElement('div');
                                item.className = 'design-file-item';
                                const thumb = document.createElement('div');
                                thumb.className = 'customer-photo-thumb';
                                if (/\.(png|jpe?g|gif|webp)$/i.test(name)) {
                                    const img = document.createElement('img');
                                    img.src = `/orders/design-files/${file.id}`;
                                    img.alt = name;
                                    thumb.appendChild(img);
                                } else {
                                    const icon = document.createElement('div');
                                    icon.className = 'design-file-icon';
                                    icon.innerHTML = '<i class="fas fa-file"></i>';
                                    thumb.appendChild(icon);
                                }
                                const link = makeLink(file);
                                link.className = 'design-file-name';
                                link.textContent = name;
                                item.append(thumb, link);
                                box.appendChild(item);
                            });
                        };
                        fillFileList(corelBox, corelFiles);
                        fillFileList(textureImagesBox, textureImages);
                        // Half-page wide tables: when a table is full, the rows continue in the table next to it
                        textureTables.innerHTML = '';
                        for (let start = 0; start < textureRows.length; start += TEXTURE_ROWS_PER_TABLE) {
                            const col = document.createElement('div');
                            col.className = 'texture-table-col';
                            const table = document.createElement('table');
                            table.className = 'table table-bordered table-sm align-middle mb-0';
                            const head = document.createElement('thead');
                            head.className = 'table-light';
                            head.innerHTML = '<tr><th class="text-center" style="width: 40%;">سایزبندی</th><th>فایل</th></tr>';
                            const body = document.createElement('tbody');
                            textureRows.slice(start, start + TEXTURE_ROWS_PER_TABLE).forEach(r => {
                                const tr = document.createElement('tr');
                                const num = document.createElement('td');
                                num.className = 'text-center';
                                num.textContent = r.row_label || '-';
                                const cell = document.createElement('td');
                                (r.files || []).forEach(file => {
                                    const a = makeLink(file);
                                    a.className = 'd-block';
                                    a.textContent = file.original_filename || file.filename;
                                    cell.appendChild(a);
                                });
                                tr.append(num, cell);
                                body.appendChild(tr);
                            });
                            table.append(head, body);
                            col.appendChild(table);
                            textureTables.appendChild(col);
                        }
                        corelWrapper.classList.toggle('d-none', corelFiles.length === 0);
                        textureImagesWrapper.classList.toggle('d-none', textureImages.length === 0);
                        textureWrapper.classList.toggle('d-none', textureRows.length === 0);
                        designSection.classList.toggle('d-none', corelFiles.length === 0 && textureImages.length === 0 && textureRows.length === 0);
                    }
                    // Handle images display
                    const imagesContainer = document.getElementById('detail-images-container');
                    const noImagesMessage = document.getElementById('detail-no-images-message');
                    if (imagesContainer && noImagesMessage) {
                        if (order.images && order.images.length > 0) {
                            noImagesMessage.style.display = 'none';
                            imagesContainer.innerHTML = order.images.map(image => `
                                <div class="col-md-4 col-sm-6" data-image-id="${image.id}">
                                    <div class="card h-100">
                                        <img src="/orders/images/${image.id}" 
                                             class="card-img-top" 
                                             alt="${image.original_filename}"
                                             style="height: 200px; object-fit: cover; cursor: pointer;"
                                             onclick="previewDetailImage('${image.id}', '${image.original_filename}')">
                                        <div class="card-body p-2">
                                            <small class="text-muted text-truncate d-block">${image.original_filename}</small>
                                        </div>
                                    </div>
                                </div>
                            `).join('');
                        } else {
                            noImagesMessage.style.display = 'block';
                            imagesContainer.innerHTML = '';
                        }
                    }
                    // Show the modal
                    detailModal.show();
                })
                .catch(error => {
                    console.error('Error fetching order details:', error);
                    // Show error message in the modal
                    const modalBody = document.querySelector('#orderDetailsModal .modal-body');
                    if (modalBody) {
                        modalBody.innerHTML = `
                            <div class="alert alert-danger">
                                <i class="fas fa-exclamation-circle me-2"></i>
                                Error loading order details: ${error.message}
                            </div>
                        `;
                    }
                });
        });
    });
}