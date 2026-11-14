// Run with: node --test tests/
const test = require('node:test');
const assert = require('node:assert');
const { chooseEmail, fillTemplate, buildEmail, formatDate } = require('../apps_script/EmailCore.gs');

const warehouses = { NTH: { name: 'North Hub', address: 'Harbour Road 12', booking: 'Portal' } };
const templates = { delivery: '{BRAND} {ORDER_ID} {DELIVERY_DATE} {WAREHOUSE_NAME}', confirmation: '{BRAND}', pickup: '{BRAND} {WEEK}' };
const order = { Brand: 'Fjordline', Order_ID: 'ORD-1', POs: '1', Supplier_no: 'K-1', Items: 10, Order_type: 'Standard',
  Incoterm: 'DAP', Buyer_email: 'buyer@x.example', Delivery_date: '2026-11-26', Warehouse: 'NTH', Week: 'CW48',
  Supplier_email: 'a@s.example' };

test('FCA wins over order type and is sent', () => {
  assert.deepStrictEqual(chooseEmail({ Incoterm: 'fca', Order_type: 'Order confirmation' }), { template: 'pickup', mode: 'send' });
});

test('order confirmation is sent, standard delivery is a draft', () => {
  assert.strictEqual(chooseEmail({ Incoterm: 'DAP', Order_type: 'Order confirmation' }).mode, 'send');
  assert.strictEqual(chooseEmail({ Incoterm: 'DAP', Order_type: 'Standard' }).mode, 'draft');
});

test('unknown order type gets no email', () => {
  assert.strictEqual(chooseEmail({ Incoterm: 'DAP', Order_type: 'Consignment' }), null);
});

test('fillTemplate replaces repeated placeholders and refuses missing ones', () => {
  assert.strictEqual(fillTemplate('{A}-{A}', { A: 'x' }), 'x-x');
  assert.throws(() => fillTemplate('{A} {B}', { A: 'x' }), /\{B\}/);
});

test('buildEmail fills subject, body, BCC to buyer and EU date', () => {
  const e = buildEmail(order, templates, warehouses);
  assert.strictEqual(e.subject, 'Delivery Fjordline ORD-1 // Halden Retail');
  assert.strictEqual(e.htmlBody, 'Fjordline ORD-1 26.11.2026 North Hub');
  assert.strictEqual(e.bcc, 'buyer@x.example');
  assert.strictEqual(formatDate('2026-11-26'), '26.11.2026');
});

test('unknown warehouse stops the email', () => {
  assert.throws(() => buildEmail({ ...order, Warehouse: 'XYZ' }, templates, warehouses), /Unknown warehouse/);
});
