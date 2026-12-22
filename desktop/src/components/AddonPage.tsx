import { addonUrl } from "../api";

/** A page an add-on brings, served by the local engine and shown inside the app. It gets the theme in its address. */
export function AddonPage({ title, path, theme }: { title: string; path: string; theme: string }) {
  return <iframe className="addon" key={path + theme} title={title} src={`${addonUrl(path)}?theme=${theme}`} />;
}
