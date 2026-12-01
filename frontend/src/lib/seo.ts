import { useEffect } from "react";

const PRODUCTION_ORIGIN = "https://autolnsure-al.vercel.app";

export interface PageMetaOptions {
  title: string;
  description: string;
  canonicalPath: string;
  robots?: string;
  jsonLd?: Record<string, unknown> | Record<string, unknown>[];
}

function upsertMeta(attr: "name" | "property", key: string, content: string): void {
  let el = document.head.querySelector<HTMLMetaElement>(`meta[${attr}="${key}"]`);
  if (!el) {
    el = document.createElement("meta");
    el.setAttribute(attr, key);
    document.head.appendChild(el);
  }
  el.setAttribute("content", content);
}

export function usePageMeta({
  title,
  description,
  canonicalPath,
  robots = "index, follow",
  jsonLd,
}: PageMetaOptions): void {
  useEffect(() => {
    const canonicalUrl = `${PRODUCTION_ORIGIN}${canonicalPath}`;
    document.title = title;
    upsertMeta("name", "description", description);
    upsertMeta("name", "robots", robots);
    upsertMeta("property", "og:title", title);
    upsertMeta("property", "og:description", description);
    upsertMeta("property", "og:url", canonicalUrl);

    let canonical = document.head.querySelector<HTMLLinkElement>('link[rel="canonical"]');
    if (!canonical) {
      canonical = document.createElement("link");
      canonical.rel = "canonical";
      document.head.appendChild(canonical);
    }
    canonical.href = canonicalUrl;

    const ldId = "autoinsure-jsonld";
    const existingLd = document.getElementById(ldId);
    if (jsonLd) {
      const script = existingLd ?? document.createElement("script");
      script.id = ldId;
      script.setAttribute("type", "application/ld+json");
      script.textContent = JSON.stringify(jsonLd);
      if (!existingLd) document.head.appendChild(script);
    } else if (existingLd) {
      existingLd.remove();
    }
  }, [title, description, canonicalPath, robots, jsonLd]);
}
