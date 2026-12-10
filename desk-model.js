"use strict";

window.StrataModel = {
  formatPercent: new Intl.NumberFormat("en", {
    style: "percent",
    maximumFractionDigits: 2,
  }).format,
};
