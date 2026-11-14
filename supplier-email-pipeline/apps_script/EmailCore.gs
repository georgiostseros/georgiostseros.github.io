/**
 * Supplier email pipeline: pure logic (no Google services).
 *
 * Kept separate from SendEmails.gs so the same code runs in Apps Script and in
 * Node (tests and preview). Decides which email an order gets and fills the
 * HTML template.
 *
 * Routing (same order of checks as the production script):
 *   1. Incoterm FCA            -> "pickup" email (supplier hands goods to our carrier), sent
 *   2. Order type confirmation -> "confirmation" email, sent
 *   3. Order type standard     -> "delivery" email, saved as a DRAFT so a person checks it first
 * The warehouse decides the address and booking instructions inside the email.
 */

var SENDER = {
  name: 'Supplier Operations - Halden Retail',
  address: 'supplier-ops@halden-retail.example'
};

var SUBJECTS = {
  delivery: 'Delivery {BRAND} {ORDER_ID} // Halden Retail',
  confirmation: 'Order confirmation {BRAND} {ORDER_ID} // Halden Retail',
  pickup: 'Pick-up {BRAND} {ORDER_ID} // Halden Retail'
};

/** Which email this order needs, and whether to send it or save a draft. */
function chooseEmail(order) {
  var incoterm = String(order.Incoterm || '').trim().toUpperCase();
  var type = String(order.Order_type || '').trim().toLowerCase();
  if (incoterm === 'FCA') return { template: 'pickup', mode: 'send' };
  if (type === 'order confirmation') return { template: 'confirmation', mode: 'send' };
  if (type === 'standard') return { template: 'delivery', mode: 'draft' };
  return null; // unknown combination: never guess, let a person decide
}

/** Replace every {PLACEHOLDER}; fail loudly if one is left unfilled. */
function fillTemplate(text, values) {
  var out = String(text).replace(/\{([A-Z_]+)\}/g, function (match, key) {
    return Object.prototype.hasOwnProperty.call(values, key) ? String(values[key]) : match;
  });
  var left = out.match(/\{[A-Z_]+\}/g);
  if (left) throw new Error('Template placeholders without a value: ' + left.join(', '));
  return out;
}

function formatDate(iso) {
  var p = String(iso).slice(0, 10).split('-'); // yyyy-mm-dd -> dd.mm.yyyy
  return p[2] + '.' + p[1] + '.' + p[0];
}

/** Everything needed to send or draft one email. */
function buildEmail(order, templates, warehouses) {
  var choice = chooseEmail(order);
  if (!choice) throw new Error('No email rule for order type "' + order.Order_type + '" / incoterm "' + order.Incoterm + '"');
  var wh = warehouses[order.Warehouse];
  if (!wh) throw new Error('Unknown warehouse: ' + order.Warehouse);

  var values = {
    BRAND: order.Brand,
    ORDER_ID: order.Order_ID,
    POS: order.POs,
    SUPPLIER_NO: order.Supplier_no,
    ITEMS: order.Items,
    DELIVERY_DATE: formatDate(order.Delivery_date),
    WEEK: order.Week,
    WAREHOUSE_NAME: wh.name,
    WAREHOUSE_ADDRESS: wh.address,
    BOOKING_INFO: wh.booking,
    SENDER_NAME: SENDER.name
  };

  return {
    to: order.Supplier_email,
    subject: fillTemplate(SUBJECTS[choice.template], values),
    htmlBody: fillTemplate(templates[choice.template], values),
    cc: SENDER.address,
    bcc: order.Buyer_email || '',      // buyer always sees what the supplier got
    replyTo: SENDER.address,
    name: SENDER.name,
    mode: choice.mode,
    template: choice.template
  };
}

// Node export (ignored by Apps Script)
if (typeof module !== 'undefined') {
  module.exports = { chooseEmail: chooseEmail, fillTemplate: fillTemplate, buildEmail: buildEmail, formatDate: formatDate, SENDER: SENDER };
}
