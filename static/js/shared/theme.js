(function () {
  try {
    var saved = localStorage.getItem('logmyojt_dark_mode');
    if (saved === '1') {
      document.documentElement.classList.add('dark-mode');
    } else if (saved === '0') {
      document.documentElement.classList.remove('dark-mode');
    }
  } catch (e) {
    // Ignore storage access errors in restricted contexts
  }

  document.addEventListener('DOMContentLoaded', function () {
    if (!document.body) return;
    var serverDark = document.body.classList.contains('dark-mode');
    if (document.body.dataset.authTheme === '1') {
      document.documentElement.classList.toggle('dark-mode', serverDark);
      try {
        localStorage.setItem('logmyojt_dark_mode', serverDark ? '1' : '0');
      } catch (e) {}
    } else if (document.documentElement.classList.contains('dark-mode')) {
      document.body.classList.add('dark-mode');
    }
  });
})();
