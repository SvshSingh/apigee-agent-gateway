// Masks customer contact details unless the caller's token carries the orders.pii scope.
// If the body cannot be read, nothing of it is returned: failing open would leak the data this exists to hide.
(function () {
  "use strict";
  var SCOPE = "orders.pii";
  var MASKED = { email: true, phone: true };

  function mask(node) {
    if (Array.isArray(node)) {
      return node.map(mask);
    }
    if (node && typeof node === "object") {
      var out = {};
      Object.keys(node).forEach(function (key) {
        out[key] = MASKED[key] && node[key] !== null ? "***" : mask(node[key]);
      });
      return out;
    }
    return node;
  }

  var granted = String(context.getVariable("scope") || "").split(" ");
  if (granted.indexOf(SCOPE) === -1) {
    try {
      context.setVariable("response.content", JSON.stringify(mask(JSON.parse(context.getVariable("response.content")))));
    } catch (e) {
      context.setVariable("response.status.code", 502);
      context.setVariable("response.content", JSON.stringify({ error: "response could not be masked" }));
    }
  }
}());
