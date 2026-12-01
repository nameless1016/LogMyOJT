document.addEventListener('DOMContentLoaded', function () {
    const form = document.getElementById('supervisor-decision-form');
    if (form) {
        const buttons = form.querySelectorAll('button[type="submit"]');
        let submitted = false;

        buttons.forEach(function (btn) {
            btn.addEventListener('click', function () {
                const hidden = form.querySelector('input[name="decision"]');
                if (hidden) {
                    hidden.value = btn.value;
                }
            });
        });

        form.addEventListener('submit', function () {
            if (submitted) {
                return;
            }
            submitted = true;
            buttons.forEach(function (btn) {
                btn.disabled = true;
            });
        });
    }

    const portalCountEl = document.getElementById('portal-selected-count');
    const portalCheckboxes = document.querySelectorAll('.portal-entry-checkbox');
    if (portalCountEl && portalCheckboxes.length) {
        function updatePortalCount() {
            let count = 0;
            portalCheckboxes.forEach(function (cb) {
                if (cb.checked) count += 1;
            });
            portalCountEl.textContent = String(count);
        }

        portalCheckboxes.forEach(function (cb) {
            cb.addEventListener('change', updatePortalCount);
        });
        updatePortalCount();
    }
});
