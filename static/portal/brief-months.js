(function (root) {
  const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];

  function monthHeading(value) {
    const match = /^(\d{4})-(\d{2})$/.exec(String(value || "").slice(0, 7));
    if (!match) return "Date not stated";
    return (MONTHS[Number(match[2]) - 1] || "Date not stated") + " " + match[1];
  }

  function monthKeyFromItem(item) {
    const key = String((item && item.document_date) || "").slice(0, 7);
    return /^\d{4}-\d{2}$/.test(key) ? key : "unknown";
  }

  function damascusMonthKey(now) {
    const parts = new Intl.DateTimeFormat("en-GB", {
      timeZone: "Asia/Damascus",
      year: "numeric",
      month: "2-digit",
    }).formatToParts(now || new Date());
    const year = (parts.find(function (part) { return part.type === "year"; }) || {}).value;
    const month = (parts.find(function (part) { return part.type === "month"; }) || {}).value;
    return year && month ? year + "-" + month : "";
  }

  function shiftMonthKey(key, delta) {
    const match = /^(\d{4})-(\d{2})$/.exec(String(key || ""));
    if (!match) return "";
    const date = new Date(Date.UTC(Number(match[1]), Number(match[2]) - 1 + Number(delta || 0), 1));
    return date.getUTCFullYear() + "-" + String(date.getUTCMonth() + 1).padStart(2, "0");
  }

  function upcomingMonthKeys(now) {
    const current = damascusMonthKey(now);
    if (!current) return [];
    return [shiftMonthKey(current, 1), current].filter(Boolean);
  }

  function monthOptions(documents, options) {
    const includeUpcoming = !!(options && options.includeUpcoming);
    const counts = {};
    (documents || []).forEach(function (item) {
      const key = monthKeyFromItem(item);
      counts[key] = (counts[key] || 0) + 1;
    });
    if (includeUpcoming) {
      upcomingMonthKeys(options && options.now).forEach(function (key) {
        if (counts[key] == null) counts[key] = 0;
      });
    }
    const keys = Object.keys(counts).filter(function (key) { return key !== "unknown"; }).sort().reverse();
    if (counts.unknown) keys.push("unknown");
    return keys.map(function (key) {
      const count = counts[key] || 0;
      return { key: key, count: count, label: monthHeading(key) + " (" + count + ")" };
    });
  }

  function emptyMonthNote(monthKey, kind) {
    const label = monthHeading(monthKey);
    if (kind === "risk assessment") return label + " assessments will appear here once issued.";
    return label + " briefs will appear here once issued.";
  }

  function defaultMonth(options) {
    const withDocs = (options || []).find(function (item) {
      return item.key !== "unknown" && item.count > 0;
    });
    if (withDocs) return withDocs.key;
    return options && options.length ? options[0].key : "all";
  }

  const api = {
    monthHeading: monthHeading,
    monthKeyFromItem: monthKeyFromItem,
    damascusMonthKey: damascusMonthKey,
    shiftMonthKey: shiftMonthKey,
    upcomingMonthKeys: upcomingMonthKeys,
    monthOptions: monthOptions,
    emptyMonthNote: emptyMonthNote,
    defaultMonth: defaultMonth,
  };
  root.EmeraldBriefMonths = api;
  if (typeof module !== "undefined" && module.exports) module.exports = api;
})(typeof window !== "undefined" ? window : global);
