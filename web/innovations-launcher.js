(() => {
  const button = document.getElementById('innovationsBtn');
  if (!button) return;
  button.addEventListener('click', () => {
    const section = button.dataset.section;
    delete button.dataset.section;
    if (window.McLab) {
      if (section && window.McLab.openSurface) window.McLab.openSurface(section);
      else window.McLab.open();
      return;
    }
    const suffix = section ? '?tab=' + encodeURIComponent(section) : '';
    window.open('/innovations' + suffix, '_blank', 'noopener');
  });
})();
