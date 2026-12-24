/* HAYA MART - Vanilla JS Enhancements: AJAX Cart, Wishlist, Toasts, Form Loaders */

document.addEventListener("DOMContentLoaded", () => {
  const csrfToken = document.querySelector('meta[name="csrf-token"]')?.getAttribute("content") || "";

  // Auto-dismiss flash alerts after 5 seconds
  document.querySelectorAll(".alert[data-auto-dismiss='true']").forEach((alertEl) => {
    setTimeout(() => {
      if (window.bootstrap && bootstrap.Alert) {
        bootstrap.Alert.getOrCreateInstance(alertEl).close();
      } else {
        alertEl.remove();
      }
    }, 5000);
  });

  // Global toast notification helper (Light theme)
  window.showHmToast = function (message, category = "info") {
    let container = document.getElementById("hmToastContainer");
    if (!container) {
      container = document.createElement("div");
      container.id = "hmToastContainer";
      container.className = "toast-container position-fixed bottom-0 end-0 p-3";
      container.style.zIndex = "1080";
      document.body.appendChild(container);
    }

    const borderClass =
      category === "success"
        ? "border-primary"
        : category === "danger"
        ? "border-danger"
        : category === "warning"
        ? "border-warning"
        : "border-info";

    const toastEl = document.createElement("div");
    toastEl.className = `toast align-items-center bg-white text-dark ${borderClass} border-2 shadow-lg show mb-2`;
    toastEl.setAttribute("role", "alert");
    toastEl.innerHTML = `
      <div class="d-flex">
        <div class="toast-body fw-medium">${escapeHtml(message)}</div>
        <button type="button" class="btn-close me-2 m-auto" aria-label="Close"></button>
      </div>
    `;
    toastEl.querySelector(".btn-close").addEventListener("click", () => toastEl.remove());
    container.appendChild(toastEl);
    setTimeout(() => toastEl.remove(), 4000);
  };

  function escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = text;
    return div.innerHTML;
  }

  // Show loading spinner on forms with data-loading
  document.querySelectorAll("form[data-loading='true']").forEach((form) => {
    form.addEventListener("submit", () => {
      if (form.checkValidity()) {
        const btn = form.querySelector("button[type='submit']");
        if (btn && !btn.dataset.submitted) {
          btn.dataset.submitted = "1";
          btn.disabled = true;
          btn.innerHTML = '<span class="spinner-border spinner-border-sm me-2"></span>Processing...';
        }
      }
    });
  });

  // AJAX Add-to-Cart buttons
  document.querySelectorAll(".js-add-to-cart").forEach((btn) => {
    btn.addEventListener("click", async (e) => {
      e.preventDefault();
      const url = btn.dataset.url;
      const qtyInput = document.getElementById(btn.dataset.qtyTarget || "");
      const quantity = qtyInput ? parseInt(qtyInput.value || "1", 10) : 1;

      btn.disabled = true;
      const prevHtml = btn.innerHTML;
      btn.innerHTML = '<span class="spinner-border spinner-border-sm me-1"></span>Adding...';

      try {
        const res = await fetch(url, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-CSRFToken": csrfToken,
            "X-Requested-With": "XMLHttpRequest",
          },
          body: JSON.stringify({ quantity }),
        });

        if (res.status === 401) {
          const data = await res.json().catch(() => ({}));
          window.location.href = data.login_url || "/login";
          return;
        }

        const data = await res.json();
        if (data.success) {
          document.querySelectorAll(".js-cart-count").forEach((badge) => {
            badge.textContent = data.cart_count;
            badge.classList.remove("d-none");
          });
          window.showHmToast(data.message || "Added to cart!", "success");
        } else {
          window.showHmToast(data.message || "Unable to add item.", "warning");
        }
      } catch (_err) {
        window.showHmToast("Network error while updating cart.", "danger");
      } finally {
        btn.disabled = false;
        btn.innerHTML = prevHtml;
      }
    });
  });

  // AJAX Wishlist Toggle buttons
  document.querySelectorAll(".js-wishlist-toggle").forEach((btn) => {
    btn.addEventListener("click", async (e) => {
      e.preventDefault();
      const url = btn.dataset.url;
      try {
        const res = await fetch(url, {
          method: "POST",
          headers: {
            "X-CSRFToken": csrfToken,
            "X-Requested-With": "XMLHttpRequest",
          },
        });
        if (res.status === 401) {
          const data = await res.json().catch(() => ({}));
          window.location.href = data.login_url || "/login";
          return;
        }
        const data = await res.json();
        if (data.success) {
          btn.classList.toggle("active", Boolean(data.in_wishlist));
          const icon = btn.querySelector("i");
          if (icon) {
            icon.className = data.in_wishlist ? "bi bi-heart-fill" : "bi bi-heart";
          }
          window.showHmToast(data.message, "success");
        }
      } catch (_err) {
        window.showHmToast("Could not update wishlist.", "danger");
      }
    });
  });

  // Newsletter subscription form
  const newsletterForm = document.getElementById("hmNewsletterForm");
  if (newsletterForm) {
    newsletterForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const emailInput = newsletterForm.querySelector("input[name='email']");
      const msgBox = document.getElementById("hmNewsletterMsg");
      if (!emailInput || !emailInput.value.trim()) return;

      try {
        const res = await fetch(newsletterForm.action, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-CSRFToken": csrfToken,
            "X-Requested-With": "XMLHttpRequest",
          },
          body: JSON.stringify({ email: emailInput.value.trim() }),
        });
        const data = await res.json();
        if (msgBox) {
          msgBox.className = `small mt-2 fw-semibold ${data.success ? "text-electric" : "text-danger"}`;
          msgBox.textContent = data.message;
        }
        if (data.success) {
          emailInput.value = "";
        }
      } catch (_err) {
        if (msgBox) {
          msgBox.className = "small mt-2 text-danger";
          msgBox.textContent = "Subscription failed. Please try again.";
        }
      }
    });
  }
});
