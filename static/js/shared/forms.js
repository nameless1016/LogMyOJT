document.addEventListener('DOMContentLoaded', function () {
  // Prevent double submissions on POST forms
  document.querySelectorAll('form').forEach(function (form) {
    const method = (form.getAttribute('method') || 'get').toLowerCase();
    if (method !== 'post' || form.dataset.noSubmitGuard === '1') {
      return;
    }

    form.addEventListener('submit', function () {
      if (form.dataset.submitting === '1') {
        return;
      }
      form.dataset.submitting = '1';

      const submitBtn = form.querySelector('button[type="submit"], input[type="submit"]');
      if (submitBtn && !submitBtn.disabled) {
        submitBtn.disabled = true;
        if (submitBtn.tagName === 'BUTTON') {
          submitBtn.textContent = submitBtn.dataset.loadingText || 'Saving...';
        }
      }
    });
  });

  // Accessible Show / Hide password toggles
  document.querySelectorAll('.btn-toggle-password').forEach(function (btn) {
    btn.addEventListener('click', function () {
      const targetId = btn.dataset.target;
      const input = targetId ? document.getElementById(targetId) : null;
      if (!input) return;
      const isHidden = input.type === 'password';
      input.type = isHidden ? 'text' : 'password';
      btn.textContent = isHidden ? 'Hide' : 'Show';
      btn.setAttribute('aria-pressed', isHidden ? 'true' : 'false');
    });
  });
});
