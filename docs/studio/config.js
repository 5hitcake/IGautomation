// Einstellungen der Studio-Seite.
window.STUDIO_CONFIG = {
  // Bestell-Endpunkt (Cloudflare-Worker des Selfie-Bots). Leer = Bestellen ausgeschaltet.
  orderUrl: "https://selfie-bot.5hitcake92.workers.dev/order",
  // Bezahl-Link (Ko-fi-Shop-Artikel). Die Bestellnummer gibt der Kunde in der Nachricht an.
  payUrl: "https://ko-fi.com/s/c7d27236fb",
  // Erst auf true setzen, wenn Impressum + Datenschutzerklaerung vollstaendig sind.
  ordersOpen: true,
  // Support per WhatsApp: Nummer international nur mit Ziffern, z. B. "4915112345678".
  // Leer = Button ausgeblendet.
  supportWhatsApp: "5491130331893",
  // Oeffentliche Adresse der Seite (fuer den Teilen-Button)
  shareUrl: "https://5hitcake.github.io/IGautomation/studio/",
};
