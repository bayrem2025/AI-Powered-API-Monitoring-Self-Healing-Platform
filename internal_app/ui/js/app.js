/**
 * Core Application Logic & Navigation Router
 */
document.addEventListener("DOMContentLoaded", () => {
  const tabBtns = document.querySelectorAll(".tab-btn");
  const tabContents = document.querySelectorAll(".tab-content");

  tabBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      const targetTab = btn.getAttribute("data-tab");

      tabBtns.forEach((b) => b.classList.remove("active"));
      tabContents.forEach((c) => c.classList.remove("active"));

      btn.classList.add("active");
      document.getElementById(`tab-${targetTab}`).classList.add("active");

      // Trigger tab specific refresh handlers
      if (targetTab === "dashboard") {
        if (window.refreshMonitoringDashboard) window.refreshMonitoringDashboard();
      } else if (targetTab === "incidents") {
        if (window.loadIncidentsTable) window.loadIncidentsTable();
      } else if (targetTab === "settings") {
        if (window.loadSettingsTable) window.loadSettingsTable();
      }
    });
  });

  // Initial load
  if (window.refreshMonitoringDashboard) window.refreshMonitoringDashboard();
  setInterval(() => {
    const activeTab = document.querySelector(".tab-btn.active")?.getAttribute("data-tab");
    if (activeTab === "dashboard" && window.refreshMonitoringDashboard) {
      window.refreshMonitoringDashboard();
    }
  }, 5000);
});
