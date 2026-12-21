const productList = document.getElementById("product-list");
const productDialog = document.getElementById("product-dialog");
const productForm = document.getElementById("product-form");
const deleteDialog = document.getElementById("delete-dialog");
const deleteForm = document.getElementById("delete-form");
const toast = document.getElementById("toast");
const rulesButton = document.getElementById("rules-button");
const rulesPopup = document.getElementById("rules-popup");
const fullRules = document.getElementById("rules-full");

let rulesTimer;
let toastTimer;
let isSaving = false;

function showRules(isShown) {
  rulesPopup.hidden = !isShown;
  rulesButton.setAttribute("aria-expanded", isShown);
}

function showToast(text) {
  clearTimeout(toastTimer);
  toast.textContent = text;
  toast.classList.add("visible");
  toastTimer = setTimeout(function () {
    toast.classList.remove("visible");
  }, 2500);
}

function currentPage() {
  return document.getElementById("table-state").dataset.page;
}

function showTable(html) {
  productList.innerHTML = html;

  // An empty catalog shows the rules in full, otherwise they sit behind the "i"
  const isEmpty = document.getElementById("table-state").dataset.total === "0";
  fullRules.hidden = !isEmpty;
  rulesButton.hidden = isEmpty;
  showRules(false);
}

// Returns the server's answer, with an error text that is empty on success
async function sendRequest(url, options) {
  let response;
  let text;
  try {
    response = await fetch(url, options);
    text = await response.text();
  } catch (error) {
    if (!(error instanceof TypeError)) {
      throw error;
    }
    return { html: "", error: "Could not reach the server. Check your connection." };
  }

  if (response.ok) {
    return { html: text, error: "" };
  }
  // Only these answers carry a message written for the seller
  if ([401, 404, 422].includes(response.status)) {
    return { html: "", error: text, status: response.status };
  }
  return { html: "", error: `Something went wrong (${response.status}). Reload the page and try again.` };
}

async function loadPage(page) {
  const result = await sendRequest(`/catalog/table?page=${page}`);
  if (result.error) {
    showToast(result.error);
    return;
  }
  showTable(result.html);
  // A manual refresh then opens the same page
  history.replaceState(null, "", `/catalog?page=${currentPage()}`);
}

function setSaving(dialog, value) {
  isSaving = value;
  for (const button of dialog.querySelectorAll("button")) {
    button.disabled = value;
  }
}

async function submitDialog(dialog, form, doneText) {
  const errorBox = form.querySelector(".error");
  errorBox.hidden = true;

  // Read before the buttons are disabled
  const body = new FormData(form);
  setSaving(dialog, true);
  const url = `${form.dataset.url}?page=${currentPage()}`;
  const result = await sendRequest(url, { method: "POST", body: body });
  setSaving(dialog, false);

  if (result.error) {
    errorBox.textContent = result.error;
    errorBox.hidden = false;
    // The pinned buttons let Save be pressed while the message is out of view
    errorBox.scrollIntoView({ block: "center" });
    // The product was removed elsewhere, so the table is out of date
    if (result.status === 404) {
      loadPage(currentPage());
    }
    return;
  }

  dialog.close();
  showTable(result.html);
  showToast(doneText);
}

function openProductForm(url, values) {
  productForm.reset();
  productForm.dataset.url = url;
  productForm.querySelector(".error").hidden = true;

  const isNew = values === null;
  if (!isNew) {
    for (const [name, value] of Object.entries(values)) {
      productForm.elements.namedItem(name).value = value;
    }
  }
  // Orders point at prod_id, so it is fixed once the product exists
  productForm.elements.namedItem("prod_id").readOnly = !isNew;
  document.getElementById("product-heading").textContent = isNew ? "Add product" : "Edit product";
  productDialog.showModal();
}

function openDeleteBox(url, title) {
  deleteForm.dataset.url = url;
  deleteForm.querySelector(".error").hidden = true;
  document.getElementById("delete-title").textContent = title;
  deleteDialog.showModal();
}

// The table is replaced after each change, so the listener sits on its parent
productList.addEventListener("click", function (event) {
  const target = event.target.closest("[data-add], [data-edit], [data-delete], [data-page-link]");
  if (target === null) {
    return;
  }
  event.preventDefault();

  if (target.hasAttribute("data-add")) {
    openProductForm("/catalog/new", null);
  } else if (target.hasAttribute("data-edit")) {
    openProductForm(target.dataset.edit, JSON.parse(target.dataset.values));
  } else if (target.hasAttribute("data-delete")) {
    openDeleteBox(target.dataset.delete, target.dataset.title);
  } else {
    loadPage(target.dataset.pageLink);
  }
});

productForm.addEventListener("submit", function (event) {
  event.preventDefault();
  const isNew = productForm.dataset.url === "/catalog/new";
  const doneText = isNew ? "Product added at the end of the list" : "Saved";
  submitDialog(productDialog, productForm, doneText);
});

deleteForm.addEventListener("submit", function (event) {
  event.preventDefault();
  submitDialog(deleteDialog, deleteForm, "Deleted");
});

for (const dialog of [productDialog, deleteDialog]) {
  dialog.querySelector("[data-close]").addEventListener("click", function () {
    dialog.close();
  });
  // Escape must not hide the box while its request is still running
  dialog.addEventListener("cancel", function (event) {
    if (isSaving) {
      event.preventDefault();
    }
  });
}

rulesButton.addEventListener("click", function () {
  // An earlier timer would close a reopened popup too soon
  clearTimeout(rulesTimer);
  showRules(rulesPopup.hidden);
  if (!rulesPopup.hidden) {
    rulesTimer = setTimeout(showRules, 8000, false);
  }
});
