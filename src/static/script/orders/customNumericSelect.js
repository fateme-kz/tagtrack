// Lets a user enter a custom numeric value while keeping the existing form field name.
// The selected preset and the custom input are mutually exclusive in submitted form data.
export function setupCustomNumericSelect({ selectId, inputId, fieldName }) {
    const select = document.getElementById(selectId);
    const input = document.getElementById(inputId);
    const label = select?.parentElement.querySelector(`label[for="${selectId}"]`);
    if (!select || !input || select.dataset.customNumericBound === '1') return null;

    select.dataset.customNumericBound = '1';

    function syncMode() {
        const customMode = select.value === '__other__';
        select.classList.toggle('d-none', customMode);
        input.classList.toggle('d-none', !customMode);
        select.disabled = customMode;
        input.disabled = !customMode;
        if (customMode) {
            select.removeAttribute('name');
            input.name = fieldName;
            if (label) label.htmlFor = inputId;
        } else {
            select.name = fieldName;
            input.removeAttribute('name');
            if (label) label.htmlFor = selectId;
        }
    }

    select.addEventListener('change', syncMode);
    input.addEventListener('input', () => select.dispatchEvent(new Event('change')));
    syncMode();

    return {
        getValue() {
            return select.value === '__other__' ? input.value : select.value;
        },
        setValue(value) {
            const normalized = value === null || value === undefined ? '' : String(value);
            const matchingOption = Array.from(select.options).find(option => {
                if (option.value === '__other__' || option.value === '') return false;
                return Number.isFinite(Number(normalized)) && Number(option.value) === Number(normalized);
            });
            if (matchingOption) {
                select.value = matchingOption.value;
                input.value = '';
            } else if (normalized !== '') {
                select.value = '__other__';
                input.value = normalized;
            } else {
                // Nothing chosen: show the empty option (the default state)
                const blank = Array.from(select.options).findIndex(option => option.value === '');
                select.selectedIndex = blank;
                input.value = '';
            }
            syncMode();
        },
        reset() {
            select.selectedIndex = 0;
            input.value = '';
            syncMode();
        },
    };
}
