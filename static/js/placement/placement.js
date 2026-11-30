document.addEventListener('DOMContentLoaded', function () {
  const form = document.querySelector('#placement-form');
  const submitBtn = document.querySelector('#placement-submit-btn');

  if (form && submitBtn) {
    form.addEventListener('submit', function () {
      submitBtn.disabled = true;
      submitBtn.textContent = 'Saving...';
    });
  }
});
