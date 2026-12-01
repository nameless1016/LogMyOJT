document.addEventListener('DOMContentLoaded', function () {
  // Copy invite code buttons
  document.querySelectorAll('.btn-copy-invite').forEach(function (btn) {
    btn.addEventListener('click', function () {
      const container = btn.closest('.invite-copy-row, .invite-hero-row');
      const input = container ? container.querySelector('input') : null;
      if (!input) return;
      input.select();
      input.setSelectionRange(0, input.value.length);
      const original = btn.textContent;
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(input.value).then(function () {
          btn.textContent = 'Copied';
          setTimeout(function () { btn.textContent = original; }, 1500);
        });
      } else {
        document.execCommand('copy');
        btn.textContent = 'Copied';
        setTimeout(function () { btn.textContent = original; }, 1500);
      }
    });
  });

  // Auto-submit roster filter selects
  const filterForm = document.getElementById('roster-filter-form');
  if (filterForm) {
    filterForm.querySelectorAll('.auto-submit-filter').forEach(function (sel) {
      sel.addEventListener('change', function () {
        filterForm.submit();
      });
    });
  }

  // Confirm before regenerating invite code
  document.querySelectorAll('.confirm-regenerate-form').forEach(function (form) {
    form.addEventListener('submit', function (e) {
      if (!window.confirm('Generate a new invite code? The old code will stop working immediately.')) {
        e.preventDefault();
      }
    });
  });

  // Confirm before deactivating an active section
  document.querySelectorAll('.confirm-toggle-form').forEach(function (form) {
    form.addEventListener('submit', function (e) {
      if (form.dataset.active === '1') {
        if (!window.confirm('Deactivate this section? Students will no longer be able to join with its code.')) {
          e.preventDefault();
        }
      }
    });
  });
});
