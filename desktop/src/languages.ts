// Languages offered in the picker (ISO 639-1). Any other code can be typed in.
export const LANGUAGES: { code: string; name: string; native: string; rtl?: boolean }[] = [
  { code: "ar", name: "Arabic", native: "العربية", rtl: true },
  { code: "en", name: "English", native: "English" },
  { code: "fr", name: "French", native: "Français" },
  { code: "de", name: "German", native: "Deutsch" },
  { code: "es", name: "Spanish", native: "Español" },
  { code: "it", name: "Italian", native: "Italiano" },
  { code: "pt", name: "Portuguese", native: "Português" },
  { code: "tr", name: "Turkish", native: "Türkçe" },
  { code: "fa", name: "Persian", native: "فارسی", rtl: true },
  { code: "ur", name: "Urdu", native: "اردو", rtl: true },
  { code: "he", name: "Hebrew", native: "עברית", rtl: true },
  { code: "ru", name: "Russian", native: "Русский" },
  { code: "uk", name: "Ukrainian", native: "Українська" },
  { code: "hi", name: "Hindi", native: "हिन्दी" },
  { code: "bn", name: "Bengali", native: "বাংলা" },
  { code: "zh", name: "Chinese (Simplified)", native: "简体中文" },
  { code: "zh-tw", name: "Chinese (Traditional)", native: "繁體中文" },
  { code: "ja", name: "Japanese", native: "日本語" },
  { code: "ko", name: "Korean", native: "한국어" },
  { code: "th", name: "Thai", native: "ไทย" },
  { code: "vi", name: "Vietnamese", native: "Tiếng Việt" },
  { code: "id", name: "Indonesian", native: "Bahasa Indonesia" },
  { code: "nl", name: "Dutch", native: "Nederlands" },
  { code: "pl", name: "Polish", native: "Polski" },
  { code: "el", name: "Greek", native: "Ελληνικά" },
  { code: "sw", name: "Swahili", native: "Kiswahili" },
];

// Engine codes that are not plain ISO 639 codes, and names the browser does not know.
const EXTRA: Record<string, string> = {
  rs_latin: "Serbian (Latin)", sr: "Serbian (Cyrillic)", "zh-tw": "Chinese (Traditional)", zh: "Chinese (Simplified)",
  abq: "Abaza", ava: "Avar", dar: "Dargwa", inh: "Ingush", lbe: "Lak", lez: "Lezghian", tab: "Tabasaran",
  bgc: "Haryanvi", mah: "Magahi", sck: "Sadri", tjk: "Tajik", ang: "Old English", pi: "Pali", mo: "Moldovan",
  kaa: "Karakalpak", bal: "Baluchi", bua: "Buriat", mhr: "Eastern Mari", xal: "Kalmyk", bh: "Bihari",
};
let display: Intl.DisplayNames | null = null;
try { display = new Intl.DisplayNames(["en"], { type: "language" }); } catch { /* old WebView: codes only */ }

/** English name for any language code Hibr or an engine uses ("ar" -> "Arabic"). */
/** The languages the user reads most (chosen in setup, changed in Read); English until then. */
export const savedLangs = (): string[] => {
  try {
    const v = JSON.parse(localStorage.getItem("hibr.langs") ?? "null");
    if (Array.isArray(v) && v.length) return v;
  } catch { /* not saved yet */ }
  return ["en"];
};
export const saveLangs = (langs: string[]) => { if (langs.length) localStorage.setItem("hibr.langs", JSON.stringify(langs)); };

export const langName = (code: string): string => {
  const known = EXTRA[code] ?? LANGUAGES.find((l) => l.code === code)?.name;
  if (known) return known;
  try {
    const name = display?.of(code);
    if (name && name.toLowerCase() !== code) return name;
  } catch { /* not a valid BCP 47 code */ }
  return code;
};

/** Picker rows for a list of codes, sorted by name. */
export const langRows = (codes: string[]) =>
  codes.map((code) => LANGUAGES.find((l) => l.code === code) ?? { code, name: langName(code), native: "" })
    .sort((a, b) => a.name.localeCompare(b.name));
