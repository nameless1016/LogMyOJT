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
        document.body.classList.toggle('dark-mode', nextChecked);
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
            document.body.classList.toggle('dark-mode', prevChecked);
          }
          showErrorToast(err.message || 'Could not save setting. Reverted.');
        });
    });
  });
});
