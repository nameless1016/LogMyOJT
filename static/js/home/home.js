// Home feature JS — interactive student dashboard.
// Controls accessible Log Hours modal (aria-modal, focus trap, Escape, focus return)
// and progress bar animation.

document.addEventListener('DOMContentLoaded', function () {
  const btnToggleLog = document.querySelector('#btn-toggle-log');
  const btnOpenFirstLog = document.querySelector('#btn-open-first-log');
  const logModal = document.querySelector('#log-modal');
  const btnCloseLogModal = document.querySelector('#btn-close-log-modal');
  const btnCancelLogModal = document.querySelector('#btn-cancel-log-modal');
  const timeLogForm = document.querySelector('#time-log-form');
  const btnSubmitLogModal = document.querySelector('#btn-submit-log-modal');
  let lastTrigger = null;

  function openLogModal(trigger) {
    if (!logModal) return;
    lastTrigger = trigger || document.activeElement;
    logModal.style.display = 'flex';
    const firstInput = logModal.querySelector('#id_log_date');
    if (firstInput) firstInput.focus();
  }

  function closeLogModal() {
    if (!logModal) return;
    logModal.style.display = 'none';
    if (lastTrigger && typeof lastTrigger.focus === 'function') {
      lastTrigger.focus();
      lastTrigger = null;
    }
  }

  if (btnToggleLog) {
    btnToggleLog.addEventListener('click', function () {
      openLogModal(btnToggleLog);
    });
  }
  if (btnOpenFirstLog) {
    btnOpenFirstLog.addEventListener('click', function () {
      openLogModal(btnOpenFirstLog);
    });
  }

  if (btnCloseLogModal) btnCloseLogModal.addEventListener('click', closeLogModal);
  if (btnCancelLogModal) btnCancelLogModal.addEventListener('click', closeLogModal);

  if (logModal) {
    logModal.addEventListener('click', function (e) {
      if (e.target === logModal) closeLogModal();
    });

    logModal.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') {
        closeLogModal();
        return;
      }
      if (e.key === 'Tab') {
        const focusables = logModal.querySelectorAll(
          'button:not([disabled]), input:not([disabled]), textarea:not([disabled]), [href]'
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

  if (timeLogForm && btnSubmitLogModal) {
    timeLogForm.addEventListener('submit', function () {
      btnSubmitLogModal.disabled = true;
      btnSubmitLogModal.textContent = 'Saving...';
    });
  }

  // Smooth progress bar fill
  const progressBar = document.querySelector('.progress-bar-fill');
  if (progressBar) {
    const targetWidth = progressBar.style.width;
    progressBar.style.width = '0%';
    setTimeout(function () {
      progressBar.style.width = targetWidth;
    }, 100);
  }
});
