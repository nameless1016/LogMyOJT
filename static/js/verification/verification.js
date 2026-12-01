document.addEventListener('DOMContentLoaded', function () {
    const form = document.getElementById('supervisor-decision-form');
    if (!form) {
        return;
    }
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
});
