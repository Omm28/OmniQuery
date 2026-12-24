'use strict';

fetch('/health').then((r) => r.json()).then((h) => {
  if (h.model) document.getElementById('modelName').textContent = h.model;
}).catch(() => { });
