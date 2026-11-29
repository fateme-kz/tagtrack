
// Persian date conversion helper (simple fallback)
document.querySelectorAll('.preview-btn').forEach(btn => {
    btn.addEventListener('click', () => {
        const orderId = btn.getAttribute('data-order-id');
        if (!orderId) return;

        const previewPanel = document.getElementById('orderPreviewPanel');
        const previewContent = document.getElementById('orderPreviewContent');
        previewContent.innerHTML = `
            <div class="text-center py-5">
                <div class="spinner-border text-primary" role="status">
                    <span class="visually-hidden">Loading...</span>
                </div>
                <p class="mt-2">در حال بارگذاری پیش‌نمایش...</p>
            </div>
        `;
        const offcanvas = new bootstrap.Offcanvas(previewPanel);
        offcanvas.show();

        fetch(`/orders/${orderId}`)
            .then(res => res.json())
            .then(data => {
                const order = data.order;
                console.log(order);
                
                if (!order) throw new Error('Order data not found');

                // Images
                let imagesHtml = '';
                if (order.images && order.images.length > 0) {
                    imagesHtml = `<div class="row g-2 mb-2">` +
                        order.images.map(img => `
                            <div class="col-4">
                                <img src="/orders/images/${img.id}" alt="${img.original_filename}" class="img-fluid rounded mb-1" style="height:120px;object-fit:cover;">
                                <div class="small text-muted text-truncate">${img.original_filename}</div>
                            </div>
                        `).join('') +
                        `</div>`;
                } else {
                    imagesHtml = `<div class="alert alert-secondary">تصویری ثبت نشده است.</div>`;
                }

                // Values
                let valuesHtml = '';
                if (order.values && Array.isArray(order.values)) {
                    const filteredValues = order.values
                        .map(v => v && v.trim() !== '' ? v.trim() : null);

                    // Label names for each index
                    const valueLabels = [
                        'نخ اول', 'نخ دوم', 'نخ سوم', 'نخ چهارم',
                        'نخ پنجم', 'نخ ششم', 'نخ هفتم', 'نخ هشتم'
                    ];

                    const items = filteredValues
                        .map((val, idx) => val ? `
                            <li class="mb-1">
                                <strong>${valueLabels[idx] ?? `مقدار ${idx + 1}`}:</strong>
                                <span class="badge bg-light text-dark">${val}</span>
                            </li>
                        ` : '')
                        .join('');

                    if (items.trim() !== '') {
                        valuesHtml = `<ul class="list-unstyled">${items}</ul>`;
                    } else {
                        valuesHtml = `<div class="alert alert-secondary">مقداری ثبت نشده</div>`;
                    }
                } else {
                    valuesHtml = `<div class="alert alert-secondary">مقداری ثبت نشده</div>`;
                }
                // Sizing table
                const escapeHtml = (v) => String(v ?? '-')
                    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
                    .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
                let sizingHtml = '';
                if (order.has_sizing && Array.isArray(order.sizes) && order.sizes.length > 0) {
                    sizingHtml = `<table class="table table-bordered table-sm text-center align-middle mb-0">
                        <thead class="table-light"><tr><th>سایزبندی</th><th>تعداد</th></tr></thead>
                        <tbody>` +
                        order.sizes.map(size => `<tr><td>${escapeHtml(size.size_label)}</td><td>${escapeHtml(size.quantity)}</td></tr>`).join('') +
                        `</tbody></table>`;
                }
                // Design files (Corel + texture table)
                let designHtml = '';
                const corelFiles = Array.isArray(order.corel_files) ? order.corel_files : [];
                const textureRows = Array.isArray(order.texture_rows) ? order.texture_rows : [];
                if (corelFiles.length > 0) {
                    designHtml += `<div class="mb-2"><div class="small text-muted">فایل کرل</div><div class="row g-2">` +
                        corelFiles.map(f => `<div class="col-4"><a href="/orders/design-files/${f.id}" target="_blank" rel="noopener">
                            <img src="/orders/design-files/${f.id}" alt="${escapeHtml(f.original_filename)}" class="img-fluid rounded" style="height:80px;object-fit:cover;"></a></div>`).join('') +
                        `</div></div>`;
                }
                if (textureRows.length > 0) {
                    designHtml += `<div class="small text-muted">فایل بافت</div>
                        <table class="table table-bordered table-sm align-middle mb-0"><thead class="table-light"><tr><th class="text-center">ردیف</th><th>فایل</th></tr></thead><tbody>` +
                        textureRows.map(r => `<tr><td class="text-center">${escapeHtml(r.row_label || null)}</td><td>` +
                            (r.files || []).map(f => `<a href="/orders/design-files/${f.id}" target="_blank" rel="noopener" class="d-block">${escapeHtml(f.original_filename)}</a>`).join('') +
                            `</td></tr>`).join('') +
                        `</tbody></table>`;
                }
                previewContent.innerHTML = `
                    <h5 class="mb-2">${order.form_number ?? '-'}</h5>
                    <span class="badge bg-info mb-2">${order.status ?? '-'}</span>
                    <hr>
                    <div class="row mb-2">
                        <div class="col-6"><strong>نام مشتری:</strong> ${order.customer_name ?? '-'}</div>
                        <div class="col-6"><strong>نام طرح:</strong> ${order.sketch_name ?? '-'}</div>
                    </div>
                    <div class="row mb-2">
                        <div class="col-6"><strong>تراکم پارچه:</strong> ${order.fabric_density ?? '-'}</div>
                        <div class="col-6"><strong>کد برش پارچه:</strong> ${order.fabric_cut ?? '-'}</div>
                    </div>
                    <div class="row mb-2">
                        <div class="col-6"><strong>عرض:</strong> ${order.width ? order.width + ' cm' : '-'}</div>
                        <div class="col-6"><strong>ارتفاع:</strong> ${order.height ? order.height + ' cm' : '-'}</div>
                    </div>
                    <div class="row mb-2">
                        <div class="col-6"><strong>تعداد:</strong> ${order.quantity ?? '-'}</div>
                        <div class="col-6"><strong>متر کل:</strong> ${order.total_length_meters ? order.total_length_meters + ' m' : '-'}</div>
                    </div>
                    ${order.is_roll === false ? `
                    <div class="row mb-2">
                        <div class="col-6"><strong>نوع آهار:</strong> ${escapeHtml(order.label_type)}</div>
                        <div class="col-6"><strong>نوع برش:</strong> ${escapeHtml(order.cut_type)}</div>
                    </div>
                    <div class="row mb-2">
                        <div class="col-6"><strong>نوع پرس:</strong> ${escapeHtml(order.lamination_type)}</div>
                        <div class="col-6"><strong>چسب:</strong> ${escapeHtml(order.fusing_type)}</div>
                    </div>` : `
                    <div class="row mb-2">
                        <div class="col-12"><span class="badge bg-info">رول</span></div>
                    </div>`}
                    <div class="row mb-2">
                        <div class="col-6"><strong>اولویت:</strong> ${order.is_priority ? '<span class="badge bg-danger">اولویت</span>' : '-'}</div>
                        <div class="col-6"><strong>خروج از دفتر:</strong> ${convertToJalali(order.exit_from_office_date)}</div>
                    </div>
                    <div class="row mb-2">
                        <div class="col-6"><strong>خروج از کارخانه:</strong> ${convertToJalali(order.exit_from_factory_date)}</div>
                        <div class="col-6"><strong>تاریخ ثبت:</strong> ${convertToJalali(order.created_at)}</div>
                    </div>
                    <div class="row mb-2">
                        <div class="col-12"><strong>ثبت‌کننده:</strong> ${order.created_by_username ?? '-'}</div>
                    </div>
                    <div class="mb-2"><strong>مشخصات طراحی:</strong> <div>${order.design_specification ?? '-'}</div></div>
                    <div class="mb-2"><strong>یادداشت دفتر:</strong> <div>${order.office_notes ?? '-'}</div></div>
                    <div class="mb-2"><strong>یادداشت کارخانه:</strong> <div>${order.factory_notes ?? '-'}</div></div>
                    <div class="mb-2"><strong>یادداشت مشتری به دفتر:</strong> <div>${order.customer_note_to_office ?? '-'}</div></div>
                    <div class="mb-2"><strong>مقادیر:</strong> ${valuesHtml}</div>
                    ${sizingHtml ? `<div class="mb-2"><strong>سایزبندی:</strong> ${sizingHtml}</div>` : ''}
                    ${designHtml ? `<div class="mb-2"><strong>فایل‌های طراحی:</strong> ${designHtml}</div>` : ''}
                    <div class="mb-2"><strong>تصاویر:</strong> ${imagesHtml}</div>
                `;
                console.log(valuesHtml);
                
            })
            .catch(error => {
                console.error('Preview panel error:', error); // <-- This logs the error to the console
                previewContent.innerHTML = `<div class="alert alert-danger">خطا: ${error.message}</div>`;
            });
    });
});