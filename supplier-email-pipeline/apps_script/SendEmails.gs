/**
 * Supplier email pipeline: Google Sheets / Gmail side.
 *
 * The person running it enters an order ID. The script finds the order in the
 * "Orders" tab (written by fetch_tickets.py), builds the right email with
 * EmailCore.gs, sends it or saves a draft, and logs it in "Emails_Sent".
 *
 * Tabs:
 *   Orders      - one row per order, headers as in data/orders_sheet.csv
 *   Templates   - Type | Html   (delivery, confirmation, pickup); editable without code
 *   Warehouses  - Code | Name | Address | Booking
 *   Emails_Sent - history log, appended by this script
 */

function onOpen() {
  SpreadsheetApp.getUi().createMenu('Supplier emails')
    .addItem('Email one order…', 'emailOrder')
    .addToUi();
}

function emailOrder() {
  var ui = SpreadsheetApp.getUi();
  var ss = SpreadsheetApp.getActiveSpreadsheet();

  var answer = ui.prompt('Supplier email', 'Order ID (e.g. ORD-48213):', ui.ButtonSet.OK_CANCEL);
  if (answer.getSelectedButton() !== ui.Button.OK) return;
  var orderId = answer.getResponseText().trim().toUpperCase();

  var order = readTable_(ss.getSheetByName('Orders')).filter(function (r) { return r.Order_ID === orderId; })[0];
  if (!order) {
    ui.alert('Order ' + orderId + ' was not found. Check the ID and try again.');
    return;
  }

  var history = ss.getSheetByName('Emails_Sent');
  var alreadySent = readTable_(history).some(function (r) { return r.Order_ID === orderId; });
  if (alreadySent && ui.alert('An email for ' + orderId + ' is already in the history. Send again?',
                              ui.ButtonSet.YES_NO) !== ui.Button.YES) {
    return;
  }

  var email;
  try {
    email = buildEmail(order, readTemplates_(ss), readWarehouses_(ss));
  } catch (e) {
    ui.alert('Not sent: ' + e.message);
    return;
  }

  var options = { htmlBody: email.htmlBody, cc: email.cc, bcc: email.bcc, replyTo: email.replyTo, name: email.name };
  if (email.mode === 'draft') {
    GmailApp.createDraft(email.to, email.subject, '', options);
  } else {
    MailApp.sendEmail(email.to, email.subject, '', options);
  }

  history.appendRow([orderId, order.POs, email.to, new Date(), order.Incoterm, order.Order_type,
                     email.template, email.mode === 'draft' ? 'Draft created' : 'Sent']);
  SpreadsheetApp.flush();
  ui.alert(email.mode === 'draft'
    ? 'Draft ready in Gmail for ' + orderId + '. Check it and press send.'
    : email.template + ' email sent for ' + orderId + '.');
}

/** Sheet with a header row -> array of objects keyed by header. */
function readTable_(sheet) {
  var values = sheet.getDataRange().getValues();
  var headers = values.shift();
  return values
    .filter(function (row) { return row.join('') !== ''; })
    .map(function (row) {
      var obj = {};
      headers.forEach(function (h, i) {
        obj[h] = row[i] instanceof Date ? Utilities.formatDate(row[i], 'UTC', 'yyyy-MM-dd') : row[i];
      });
      return obj;
    });
}

function readTemplates_(ss) {
  var out = {};
  readTable_(ss.getSheetByName('Templates')).forEach(function (r) { out[r.Type] = r.Html; });
  return out;
}

function readWarehouses_(ss) {
  var out = {};
  readTable_(ss.getSheetByName('Warehouses')).forEach(function (r) {
    out[r.Code] = { name: r.Name, address: r.Address, booking: r.Booking };
  });
  return out;
}
