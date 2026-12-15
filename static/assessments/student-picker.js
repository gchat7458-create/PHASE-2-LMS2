(() => {
  const search = document.getElementById("student-search");
  const list = document.getElementById("student-options");
  const count = document.getElementById("student-count");
  const selectVisible = document.getElementById("select-visible-students");
  const clearSelection = document.getElementById("clear-student-selection");
  if (!search || !list || !count || !selectVisible || !clearSelection) return;

  const items = [...list.querySelectorAll("label")];
  const update = () => {
    const query = search.value.trim().toLowerCase();
    let matchingCount = 0;
    let selectedCount = 0;
    for (const item of items) {
      const checkbox = item.querySelector('input[type="checkbox"]');
      const matches = item.textContent.toLowerCase().includes(query);
      item.hidden = !matches;
      if (matches) matchingCount++;
      if (checkbox?.checked) selectedCount++;
    }
    count.textContent = `${selectedCount} selected · ${matchingCount} matching students`;
  };

  selectVisible.addEventListener("click", () => {
    for (const item of items) {
      const checkbox = item.querySelector('input[type="checkbox"]');
      if (!item.hidden && checkbox) checkbox.checked = true;
    }
    update();
  });

  clearSelection.addEventListener("click", () => {
    for (const item of items) {
      const checkbox = item.querySelector('input[type="checkbox"]');
      if (checkbox) checkbox.checked = false;
    }
    update();
  });

  search.addEventListener("input", update);
  list.addEventListener("change", update);
  update();
})();
