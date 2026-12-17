import english from "./en.json";

export const language = localStorage.getItem("ct-language")==="en"?"en":"fr";
export const themePreference = localStorage.getItem("ct-theme") || "light";
export function t(text){
  if(language!=="en" || typeof text!=="string")return text;
  if(text.startsWith("alerte négative "))return text.replace("alerte négative",english["alerte négative"]);
  if(!Object.hasOwn(english,text.trim()))return text;
  return text.replace(text.trim(),()=>english[text.trim()]);
}
export function applyTheme(theme){
  const light=theme==="light" || (theme==="system" && matchMedia("(prefers-color-scheme: light)").matches);
  document.documentElement.dataset.theme=light?"light":"dark";
}
document.documentElement.lang=language;
if(language==="en")document.title="CrypTrading · Dashboard";
applyTheme(themePreference);
matchMedia("(prefers-color-scheme: light)").addEventListener("change",()=>{
  if(localStorage.getItem("ct-theme")==="system")applyTheme("system");
});
