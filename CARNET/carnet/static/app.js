// Small enhancements on top of plain HTML forms.
// The app still works with JavaScript turned off.

// Ask before destructive actions (forms marked with data-confirm).
document.querySelectorAll("form[data-confirm]").forEach((form) => {
  form.addEventListener("submit", (event) => {
    if (!confirm(form.dataset.confirm)) event.preventDefault();
  });
});

// Tick a task's checkbox to mark it done without reloading the page.
const csrfToken = document.querySelector('meta[name="csrf-token"]').content;

document.querySelectorAll(".toggle-form").forEach((form) => {
  const checkbox = form.querySelector(".toggle");
  checkbox.addEventListener("change", async () => {
    const item = form.closest(".task");
    try {
      const response = await fetch(form.action, {
        method: "POST",
        headers: { "X-CSRF-Token": csrfToken, "X-Requested-With": "fetch" },
      });
      if (!response.ok) throw new Error(response.status);
      const data = await response.json();
      item.classList.toggle("done", data.done);
    } catch (err) {
      checkbox.checked = !checkbox.checked; // undo the tick if the server refused
      alert("Couldn't update the task. Please reload and try again.");
    }
  });
});
