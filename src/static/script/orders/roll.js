// Roll switch (رول هست؟) shared by the "new order" and "edit order" forms.
// ON: the order is a roll and the four print/finishing boxes are hidden.
// OFF (default): the four boxes (آهار، برش، پرس، چسب) are shown.

export function setupRollSwitch(options) {
    const checkbox = document.getElementById(options.checkboxId);
    const details = document.getElementById(options.detailsId);
    if (!checkbox || !details || checkbox.dataset.rollBound === '1') return null;
    checkbox.dataset.rollBound = '1';

    function apply() {
        details.classList.toggle('d-none', checkbox.checked);
    }

    checkbox.addEventListener('change', apply);
    apply();

    return {
        // isRoll comes from the saved order; anything but an explicit false means roll
        load(isRoll) {
            checkbox.checked = isRoll !== false;
            apply();
        },
        // Back to the default state (not a roll)
        reset() {
            checkbox.checked = false;
            apply();
        },
    };
}
