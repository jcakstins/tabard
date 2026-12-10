"use strict";
// Dates in UTC, whatever the machine's time zone, so a chart draws the same anywhere: a time shows as its data writes it.
// Vega formats and steps through time with the local-time methods of Date and parses dates with Date.parse; here
// those read and write UTC, `new Date(year, month, ...)` means UTC, and an ISO date and time without a zone ("2026-01-05
// 09:30", as pandas writes one) is read as UTC (ECMAScript reads it as local time; a date alone is UTC already). It
// runs before Vega, in V8 when tabard draws a chart and in each HTML page with a live chart, so both agree.
(() => {
  const NativeDate = Date;
  const methods = NativeDate.prototype;
  for (const part of ["FullYear", "Month", "Date", "Day", "Hours", "Minutes", "Seconds", "Milliseconds"]) {
    methods[`get${part}`] = methods[`getUTC${part}`];
    if (part !== "Day") methods[`set${part}`] = methods[`setUTC${part}`];
  }
  methods.getTimezoneOffset = () => 0;
  const zoneless = /^\d{4}-\d\d-\d\d[T ]\d\d:\d\d(:\d\d(\.\d+)?)?$/;
  const parse = (text) => NativeDate.parse(zoneless.test(text) ? `${text.replace(" ", "T")}Z` : text);
  globalThis.Date = new Proxy(NativeDate, {
    construct(target, args, newTarget) {
      if (args.length > 1) return Reflect.construct(target, [NativeDate.UTC(...args)], newTarget);
      if (typeof args[0] === "string") return Reflect.construct(target, [parse(args[0])], newTarget);
      return Reflect.construct(target, args, newTarget);
    },
    get(target, name) {
      return name === "parse" ? parse : Reflect.get(target, name);
    },
  });
})();
