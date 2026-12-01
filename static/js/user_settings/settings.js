// Settings feature JS — saves toggles via fetch and reverts + shows an error toast on failure.

document.addEventListener('DOMContentLoaded', function () {
  const form = document.getElementById('settings-form');
  const toast = document.getElementById('settings-toast');
  if (!form) return;

  function showErrorToast(msg) {
    if (!toast) return;
    toast.textContent = msg;
    toast.style.display = 'block';
    setTimeout(function () {
      toast.style.display = 'none';
    }, 4000);
  }

  document.querySelectorAll('.settings-autosave').forEach(function (toggle) {
    toggle.addEventListener('change', function () {
      const nextChecked = toggle.checked;
      const prevChecked = !nextChecked;

      if (toggle.name === 'dark_mode') {
        document.documentElement.classList.toggle('dark-mode', nextChecked);
        document.body.classList.toggle('dark-mode', nextChecked);
        try {
          localStorage.setItem('logmyojt_dark_mode', nextChecked ? '1' : '0');
        } catch (e) {}
      }

      const formData = new FormData(form);
      fetch(form.getAttribute('action') || window.location.pathname, {
        method: 'POST',
        headers: {
          'X-Requested-With': 'XMLHttpRequest',
        },
        body: formData,
        credentials: 'same-origin',
      })
        .then(function (resp) {
          if (!resp.ok) {
            return resp.json().catch(function () {
              return {};
            }).then(function (data) {
              throw new Error(data.error || 'Could not save setting. Reverted.');
            });
          }
          return resp.json();
        })
        .then(function (data) {
          if (!data || data.ok !== true) {
            throw new Error((data && data.error) || 'Could not save setting. Reverted.');
          }
        })
        .catch(function (err) {
          toggle.checked = prevChecked;
          if (toggle.name === 'dark_mode') {
            document.documentElement.classList.toggle('dark-mode', prevChecked);
            document.body.classList.toggle('dark-mode', prevChecked);
            try {
              localStorage.setItem('logmyojt_dark_mode', prevChecked ? '1' : '0');
            } catch (e) {}
          }
          showErrorToast(err.message || 'Could not save setting. Reverted.');
        });
    });
  });

  // Auto-submit "Share my progress" toggle
  const sharingToggle = document.querySelector('.school-sharing-autosave');
  if (sharingToggle) {
    sharingToggle.addEventListener('change', function () {
      sharingToggle.closest('form').submit();
    });
  }

  // Confirm before leaving section
  const leaveForm = document.querySelector('.leave-section-form');
  if (leaveForm) {
    leaveForm.addEventListener('submit', function (e) {
      if (!window.confirm('Leave this section? Your coordinator will no longer see your progress.')) {
        e.preventDefault();
      }
    });
  }
});
