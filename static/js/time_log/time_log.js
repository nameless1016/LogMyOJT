document.addEventListener('DOMContentLoaded', function () {
  // Disable submit button on log form submission
  const pageForm = document.querySelector('#time-log-page-form');
  const pageSubmitBtn = document.querySelector('#log-form-submit-btn');
  if (pageForm && pageSubmitBtn) {
    pageForm.addEventListener('submit', function () {
      pageSubmitBtn.disabled = true;
      pageSubmitBtn.textContent = 'Saving...';
    });
  }

  // Accessible Delete Confirmation Modal on /logs/
  const deleteModal = document.querySelector('#delete-log-modal');
  const deleteForm = document.querySelector('#delete-log-form');
  const deleteDateLabel = document.querySelector('#delete-log-date');
  const closeDeleteBtn = document.querySelector('#btn-close-delete-modal');
  const cancelDeleteBtn = document.querySelector('#btn-cancel-delete-modal');
  const confirmDeleteBtn = document.querySelector('#btn-confirm-delete-log');
  let lastTriggerBtn = null;

  function closeDeleteModal() {
    if (!deleteModal) return;
    deleteModal.style.display = 'none';
    if (lastTriggerBtn) {
      lastTriggerBtn.focus();
      lastTriggerBtn = null;
    }
  }

  document.querySelectorAll('.btn-delete-log').forEach(function (btn) {
    btn.addEventListener('click', function () {
      if (!deleteModal || !deleteForm) return;
      lastTriggerBtn = btn;
      deleteForm.action = btn.dataset.deleteUrl;
      if (deleteDateLabel) {
        deleteDateLabel.textContent = btn.dataset.logDate || '';
      }
      deleteModal.style.display = 'flex';
      if (cancelDeleteBtn) cancelDeleteBtn.focus();
    });
  });

  if (closeDeleteBtn) closeDeleteBtn.addEventListener('click', closeDeleteModal);
  if (cancelDeleteBtn) cancelDeleteBtn.addEventListener('click', closeDeleteModal);

  if (deleteModal) {
    deleteModal.addEventListener('click', function (e) {
      if (e.target === deleteModal) closeDeleteModal();
    });

    deleteModal.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') {
        closeDeleteModal();
        return;
      }
      if (e.key === 'Tab') {
        const focusables = deleteModal.querySelectorAll(
          'button:not([disabled]), [href], input:not([disabled])'
        );
        if (!focusables.length) return;
        const first = focusables[0];
        const last = focusables[focusables.length - 1];
        if (e.shiftKey && document.activeElement === first) {
          e.preventDefault();
          last.focus();
        } else if (!e.shiftKey && document.activeElement === last) {
          e.preventDefault();
          first.focus();
        }
      }
    });
  }

  if (deleteForm && confirmDeleteBtn) {
    deleteForm.addEventListener('submit', function () {
      confirmDeleteBtn.disabled = true;
      confirmDeleteBtn.textContent = 'Deleting...';
    });
  }

  // Select-all checkbox for bulk verification
  const selectAllCheckbox = document.querySelector('#select-all-logs');
  const bulkCheckboxes = document.querySelectorAll('.bulk-log-checkbox');
  if (selectAllCheckbox) {
    selectAllCheckbox.addEventListener('change', function () {
      bulkCheckboxes.forEach(function (cb) {
        cb.checked = selectAllCheckbox.checked;
      });
    });
  }

  // Copy review link fallback buttons
  document.querySelectorAll('.btn-copy-link').forEach(function (btn) {
    btn.addEventListener('click', function () {
      const row = btn.closest('.copy-link-row');
      const input = row ? row.querySelector('.copy-link-input') : null;
      if (!input) return;
      input.select();
      input.setSelectionRange(0, input.value.length);
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(input.value).then(function () {
          btn.textContent = 'Copied';
          setTimeout(function () { btn.textContent = 'Copy link'; }, 1500);
        });
      } else {
        document.execCommand('copy');
        btn.textContent = 'Copied';
        setTimeout(function () { btn.textContent = 'Copy link'; }, 1500);
      }
    });
  });
});
