// Optional sizing table (سایزبندی) shared by the "new order" and "edit order" forms.
//
// Markup it expects (ids are built from the options below):
//   <input type="checkbox" id="{checkboxId}" name="{checkboxName}">
//   <div id="{wrapperId}" class="d-none"> ... <tbody id="{bodyId}"></tbody> ... <button id="{addBtnId}"> </div>
// Every row posts two fields named {labelName} and {quantityName}.

function escapeAttr(value) {
    return String(value ?? '')
        .replace(/&/g, '&amp;')
        .replace(/"/g, '&quot;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;');
}

export function setupSizingTable(options) {
    const checkbox = document.getElementById(options.checkboxId);
    const wrapper = document.getElementById(options.wrapperId);
    const body = document.getElementById(options.bodyId);
    const addBtn = document.getElementById(options.addBtnId);
    if (!checkbox || !wrapper || !body || !addBtn || checkbox.dataset.sizingBound === '1') return null;
    checkbox.dataset.sizingBound = '1';

    function createRow(label = '', quantity = '') {
        const row = document.createElement('tr');
        row.innerHTML = `
            <td>
                <input type="text" class="form-control form-control-sm" name="${options.labelName}"
                       maxlength="100" placeholder="مثلاً XL" value="${escapeAttr(label)}">
            </td>
            <td>
                <input type="number" class="form-control form-control-sm" name="${options.quantityName}"
                       min="0" step="1" placeholder="0" value="${escapeAttr(quantity)}">
            </td>
            <td class="text-center" style="width: 56px;">
                <button type="button" class="btn btn-outline-danger btn-sm sizing-remove-row" aria-label="حذف ردیف">
                    <i class="fas fa-trash"></i>
                </button>
            </td>
        `;
        return row;
    }

    function addRow(label, quantity) {
        const row = createRow(label, quantity);
        body.appendChild(row);
        return row;
    }

    function clearRows() {
        body.innerHTML = '';
    }

    function toggle() {
        const on = checkbox.checked;
        wrapper.classList.toggle('d-none', !on);
        // First time it is switched on: start with one empty row the user can fill in.
        if (on && body.children.length === 0) addRow();
    }

    // Delete button at the end of each row (event delegation, rows are created dynamically)
    body.addEventListener('click', function (e) {
        const btn = e.target.closest('.sizing-remove-row');
        if (!btn) return;
        btn.closest('tr').remove();
        // Never leave the table without a row to type in
        if (body.children.length === 0) addRow();
    });

    addBtn.addEventListener('click', function () {
        const row = addRow();
        const firstInput = row.querySelector('input');
        if (firstInput) firstInput.focus();
    });

    checkbox.addEventListener('change', toggle);

    return {
        // Fill the table from saved data (used by the edit form)
        load(hasSizing, sizes) {
            clearRows();
            checkbox.checked = !!hasSizing;
            if (hasSizing) {
                (sizes || []).forEach(s => addRow(s.size_label ?? '', s.quantity ?? ''));
            }
            toggle();
        },
        // Back to the unchecked, empty state
        reset() {
            clearRows();
            checkbox.checked = false;
            toggle();
        },
    };
}
