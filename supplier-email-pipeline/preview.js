// Step 2 preview: runs the same EmailCore.gs logic as Apps Script, in Node,
// on data/orders_sheet.csv, and writes each email as an HTML file to output/.
// No Google account needed. Usage: node preview.js
const fs = require('fs');
const path = require('path');
const { buildEmail } = require('./apps_script/EmailCore.gs');

const here = __dirname;

function parseCsv(text) {
  // Small CSV parser that handles quoted fields with commas.
  const rows = [];
  let row = [], field = '', quoted = false;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (quoted) {
      if (c === '"' && text[i + 1] === '"') { field += '"'; i++; }
      else if (c === '"') quoted = false;
      else field += c;
    } else if (c === '"') quoted = true;
    else if (c === ',') { row.push(field); field = ''; }
    else if (c === '\n') { row.push(field); rows.push(row); row = []; field = ''; }
    else if (c !== '\r') field += c;
  }
  if (field || row.length) { row.push(field); rows.push(row); }
  const [headers, ...data] = rows;
  return data.map(r => Object.fromEntries(headers.map((h, i) => [h, r[i] ?? ''])));
}

function loadTemplates() {
  const out = {};
  for (const name of ['delivery', 'confirmation', 'pickup']) {
    out[name] = fs.readFileSync(path.join(here, 'templates', `${name}.html`), 'utf8');
  }
  return out;
}

function loadWarehouses() {
  const out = {};
  for (const r of parseCsv(fs.readFileSync(path.join(here, 'data', 'warehouses.csv'), 'utf8'))) {
    out[r.Code] = { name: r.Name, address: r.Address, booking: r.Booking };
  }
  return out;
}

function main() {
  const orders = parseCsv(fs.readFileSync(path.join(here, 'data', 'orders_sheet.csv'), 'utf8'));
  const templates = loadTemplates();
  const warehouses = loadWarehouses();
  const outDir = path.join(here, 'output');
  fs.mkdirSync(outDir, { recursive: true });

  for (const order of orders) {
    try {
      const e = buildEmail(order, templates, warehouses);
      const header = `<div style="font-family:monospace;font-size:12px;background:#f3f3f3;padding:8px;margin-bottom:12px">`
        + `To: ${e.to}<br>Cc: ${e.cc}<br>Bcc: ${e.bcc || '-'}<br>Subject: ${e.subject}<br>Action: ${e.mode}</div>`;
      fs.writeFileSync(path.join(outDir, `${order.Order_ID}_${e.template}.html`), header + e.htmlBody);
      console.log(`${order.Order_ID.padEnd(10)} ${e.template.padEnd(13)} ${e.mode.padEnd(6)} -> ${e.to}`);
    } catch (err) {
      console.log(`${order.Order_ID.padEnd(10)} SKIPPED: ${err.message}`);
    }
  }
}

main();
