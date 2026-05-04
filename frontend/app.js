const API_BASE = "http://127.0.0.1:8000/api";

const loadBtn = document.getElementById("loadBtn");
const userIdInput = document.getElementById("userId");
const listEl = document.getElementById("recommendationsList");

function renderItems(items, productsById) {
  listEl.innerHTML = "";
  if (!items.length) {
    listEl.innerHTML = "<li>Нет рекомендаций.</li>";
    return;
  }

  items.forEach((item) => {
    const li = document.createElement("li");
    const product = productsById[item.product_id];
    if (product) {
      li.textContent = `#${product.id} ${product.name} (${product.category}, ${product.franchise}) - $${product.price.toFixed(2)} | score=${item.score.toFixed(4)}`;
    } else {
      li.textContent = `Product #${item.product_id} | score=${item.score.toFixed(4)}`;
    }
    listEl.appendChild(li);
  });
}

async function loadRecommendations() {
  const userId = Number(userIdInput.value || 1);
  listEl.innerHTML = "<li>Загрузка...</li>";

  try {
    const recResp = await fetch(`${API_BASE}/recommendations/${userId}?limit=10`);
    if (!recResp.ok) throw new Error(`API error: ${recResp.status}`);
    const recData = await recResp.json();
    const ids = recData.items.map((x) => x.product_id).join(",");

    let productsById = {};
    if (ids) {
      const prodResp = await fetch(`${API_BASE}/products?ids=${ids}`);
      if (prodResp.ok) {
        const products = await prodResp.json();
        productsById = Object.fromEntries(products.map((p) => [p.id, p]));
      }
    }

    renderItems(recData.items, productsById);
  } catch (err) {
    listEl.innerHTML = `<li>Ошибка: ${err.message}</li>`;
  }
}

loadBtn.addEventListener("click", loadRecommendations);
