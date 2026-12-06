import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { ChevronDown, Menu, ShieldCheck, X } from "lucide-react";
import { Button } from "@/components/ui/button";

interface MegaColumn {
  heading: string;
  links: { label: string; to: string }[];
}

const PRODUCTS_MEGA_MENU: MegaColumn[] = [
  {
    heading: "Car Insurance",
    links: [
      { label: "Car Insurance", to: "/insurance/car" },
      { label: "Comprehensive Car Insurance", to: "/insurance/car/comprehensive" },
      { label: "Third-Party Car Insurance", to: "/insurance/car/third-party" },
      { label: "Own-Damage Car Insurance", to: "/insurance/car/own-damage" },
      { label: "Zero-Depreciation Car Insurance", to: "/insurance/car/zero-depreciation" },
    ],
  },
  {
    heading: "Bike Insurance",
    links: [
      { label: "Bike Insurance", to: "/insurance/bike" },
      { label: "Scooter Insurance", to: "/insurance/bike#ev-and-scooters" },
      { label: "Comprehensive Bike Insurance", to: "/insurance/bike/comprehensive" },
      { label: "Third-Party Bike Insurance", to: "/insurance/bike/third-party" },
    ],
  },
  {
    heading: "AI Products and Services",
    links: [
      { label: "AI Claim Amount Estimator", to: "/enterprise#estimator" },
      { label: "Fraud Risk Detection", to: "/enterprise#fraud" },
      { label: "InsureMate AI Assistant", to: "/why-autoinsure#insuremate" },
      { label: "Claims Tracking", to: "/knowledge-hub#claims" },
      { label: "Garage Locator", to: "/knowledge-hub#garages" },
      { label: "Roadside Assistance", to: "/knowledge-hub#roadside" },
    ],
  },
  {
    heading: "Enterprise Solutions",
    links: [
      { label: "Insurance Claims Intelligence", to: "/enterprise#intelligence" },
      { label: "Claims Analytics", to: "/enterprise#analytics" },
      { label: "Fraud Analytics", to: "/enterprise#fraud" },
      { label: "Insurance Reserve Prediction", to: "/enterprise#reserves" },
      { label: "Enterprise Dashboard", to: "/enterprise" },
    ],
  },
];

const SUPPORT_LINKS = [
  { label: "Help Center", to: "/support-center" },
  { label: "FAQs", to: "/glossary#faqs" },
  { label: "Contact Support", to: "/support-center#contact" },
  { label: "Claims Help", to: "/support-center#claims-help" },
  { label: "Report an Issue", to: "/support-center#report-issue" },
];

export function PublicHeader() {
  const [productsOpen, setProductsOpen] = useState(false);
  const [supportOpen, setSupportOpen] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [mobileProductsOpen, setMobileProductsOpen] = useState(false);
  const [mobileSupportOpen, setMobileSupportOpen] = useState(false);
  const [openMobileCategory, setOpenMobileCategory] = useState<string | null>(null);
  const headerRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setProductsOpen(false);
        setSupportOpen(false);
        setMobileOpen(false);
      }
    };
    const onPointerDown = (e: MouseEvent) => {
      if (headerRef.current && !headerRef.current.contains(e.target as Node)) {
        setProductsOpen(false);
        setSupportOpen(false);
      }
    };
    document.addEventListener("keydown", onKeyDown);
    document.addEventListener("mousedown", onPointerDown);
    return () => {
      document.removeEventListener("keydown", onKeyDown);
      document.removeEventListener("mousedown", onPointerDown);
    };
  }, []);

  const closeAll = () => {
    setProductsOpen(false);
    setSupportOpen(false);
    setMobileOpen(false);
  };

  return (
    <header ref={headerRef} className="sticky top-0 z-40 border-b bg-card/95 backdrop-blur">
      <div className="mx-auto flex h-16 max-w-7xl items-center justify-between gap-4 px-4 sm:px-6">
        {/* Left — Brand */}
        <Link
          to="/"
          onClick={closeAll}
          className="flex items-center gap-2.5 font-bold tracking-tight text-primary"
        >
          <ShieldCheck className="h-7 w-7 shrink-0" aria-hidden="true" />
          <span className="text-lg">AutoInsure AI</span>
        </Link>

        {/* Center — Desktop Navigation */}
        <nav aria-label="Primary website navigation" className="hidden items-center gap-1 lg:flex">
          <div
            className="relative"
            onMouseEnter={() => {
              setProductsOpen(true);
              setSupportOpen(false);
            }}
            onMouseLeave={() => setProductsOpen(false)}
          >
            <button
              type="button"
              aria-expanded={productsOpen}
              aria-controls="products-mega-menu"
              onClick={() => {
                setProductsOpen((prev) => !prev);
                setSupportOpen(false);
              }}
              className="inline-flex items-center gap-1 rounded-md px-3 py-2 text-sm font-medium text-foreground transition-colors hover:bg-secondary"
            >
              Products
              <ChevronDown className="h-4 w-4" aria-hidden="true" />
            </button>

            {productsOpen && (
              <div
                id="products-mega-menu"
                className="fixed left-1/2 top-16 z-50 w-[min(92vw,960px)] -translate-x-1/2 rounded-b-xl border bg-card p-6 shadow-xl"
              >
                <div className="grid grid-cols-4 gap-6">
                  {PRODUCTS_MEGA_MENU.map((col) => (
                    <div key={col.heading} className="space-y-2.5">
                      <p className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                        {col.heading}
                      </p>
                      <ul className="space-y-1.5">
                        {col.links.map((item) => (
                          <li key={item.label}>
                            <Link
                              to={item.to}
                              onClick={closeAll}
                              className="block rounded px-2 py-1 text-sm text-foreground transition-colors hover:bg-secondary hover:text-primary"
                            >
                              {item.label}
                            </Link>
                          </li>
                        ))}
                      </ul>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>

          <Link
            to="/health"
            onClick={closeAll}
            className="rounded-md px-3 py-2 text-sm font-medium text-foreground transition-colors hover:bg-secondary"
          >
            Health Insurance
          </Link>
          <Link
            to="/life"
            onClick={closeAll}
            className="rounded-md px-3 py-2 text-sm font-medium text-foreground transition-colors hover:bg-secondary"
          >
            Life Insurance
          </Link>

          <Link
            to="/enterprise"
            onClick={closeAll}
            className="rounded-md px-3 py-2 text-sm font-medium text-foreground transition-colors hover:bg-secondary"
          >
            Enterprise
          </Link>

          <Link
            to="/why-autoinsure"
            onClick={closeAll}
            className="rounded-md px-3 py-2 text-sm font-medium text-foreground transition-colors hover:bg-secondary"
          >
            Why AutoInsure AI?
          </Link>

          <div
            className="relative"
            onMouseEnter={() => {
              setSupportOpen(true);
              setProductsOpen(false);
            }}
            onMouseLeave={() => setSupportOpen(false)}
          >
            <button
              type="button"
              aria-expanded={supportOpen}
              aria-controls="support-menu"
              onClick={() => {
                setSupportOpen((prev) => !prev);
                setProductsOpen(false);
              }}
              className="inline-flex items-center gap-1 rounded-md px-3 py-2 text-sm font-medium text-foreground transition-colors hover:bg-secondary"
            >
              Support
              <ChevronDown className="h-4 w-4" aria-hidden="true" />
            </button>

            {supportOpen && (
              <div
                id="support-menu"
                className="absolute left-0 top-full z-50 mt-0.5 w-52 rounded-lg border bg-card p-2 shadow-lg"
              >
                <ul className="space-y-1">
                  {SUPPORT_LINKS.map((item) => (
                    <li key={item.label}>
                      <Link
                        to={item.to}
                        onClick={closeAll}
                        className="block rounded px-3 py-1.5 text-sm text-foreground transition-colors hover:bg-secondary hover:text-primary"
                      >
                        {item.label}
                      </Link>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        </nav>

        {/* Right — Desktop Auth Buttons */}
        <div className="hidden items-center gap-2.5 lg:flex">
          <Button asChild variant="outline" size="sm">
            <Link to="/login" onClick={closeAll}>
              Log In
            </Link>
          </Button>
          <Button asChild size="sm">
            <Link to="/register" onClick={closeAll}>
              Sign Up
            </Link>
          </Button>
        </div>

        {/* Mobile Menu Toggle */}
        <Button
          type="button"
          variant="ghost"
          size="icon"
          className="lg:hidden"
          aria-label={mobileOpen ? "Close website menu" : "Open website menu"}
          aria-expanded={mobileOpen}
          onClick={() => setMobileOpen((prev) => !prev)}
        >
          {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
        </Button>
      </div>

      {/* Mobile Expandable Navigation */}
      {mobileOpen && (
        <nav
          aria-label="Mobile website navigation"
          className="border-t bg-card px-4 py-4 lg:hidden"
        >
          <div className="space-y-2">
            <div>
              <button
                type="button"
                aria-expanded={mobileProductsOpen}
                onClick={() => setMobileProductsOpen((prev) => !prev)}
                className="flex w-full items-center justify-between rounded-md px-3 py-2.5 text-left text-sm font-semibold hover:bg-secondary"
              >
                <span>Products</span>
                <ChevronDown
                  className={`h-4 w-4 transition-transform ${mobileProductsOpen ? "rotate-180" : ""}`}
                  aria-hidden="true"
                />
              </button>
              {mobileProductsOpen && (
                <div className="mt-1 space-y-1 pl-3">
                  {PRODUCTS_MEGA_MENU.map((col) => {
                    const isCatOpen = openMobileCategory === col.heading;
                    return (
                      <div key={col.heading}>
                        <button
                          type="button"
                          aria-expanded={isCatOpen}
                          onClick={() =>
                            setOpenMobileCategory((prev) =>
                              prev === col.heading ? null : col.heading
                            )
                          }
                          className="flex w-full items-center justify-between rounded px-2.5 py-2 text-left text-xs font-semibold uppercase tracking-wider text-muted-foreground hover:bg-secondary"
                        >
                          <span>{col.heading}</span>
                          <ChevronDown
                            className={`h-3.5 w-3.5 transition-transform ${isCatOpen ? "rotate-180" : ""}`}
                            aria-hidden="true"
                          />
                        </button>
                        {isCatOpen && (
                          <ul className="space-y-1 pl-3 pb-1">
                            {col.links.map((item) => (
                              <li key={item.label}>
                                <Link
                                  to={item.to}
                                  onClick={closeAll}
                                  className="block rounded px-2.5 py-1.5 text-sm hover:bg-secondary"
                                >
                                  {item.label}
                                </Link>
                              </li>
                            ))}
                          </ul>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}
            </div>

            <Link
              to="/health"
              onClick={closeAll}
              className="block rounded-md px-3 py-2 text-sm font-medium hover:bg-secondary"
            >
              Health Insurance
            </Link>
            <Link
              to="/life"
              onClick={closeAll}
              className="block rounded-md px-3 py-2 text-sm font-medium hover:bg-secondary"
            >
              Life Insurance
            </Link>
            <Link
              to="/enterprise"
              onClick={closeAll}
              className="block rounded-md px-3 py-2.5 text-sm font-semibold hover:bg-secondary"
            >
              Enterprise
            </Link>

            <Link
              to="/why-autoinsure"
              onClick={closeAll}
              className="block rounded-md px-3 py-2.5 text-sm font-semibold hover:bg-secondary"
            >
              Why AutoInsure AI?
            </Link>

            <div>
              <button
                type="button"
                aria-expanded={mobileSupportOpen}
                onClick={() => setMobileSupportOpen((prev) => !prev)}
                className="flex w-full items-center justify-between rounded-md px-3 py-2.5 text-left text-sm font-semibold hover:bg-secondary"
              >
                <span>Support</span>
                <ChevronDown
                  className={`h-4 w-4 transition-transform ${mobileSupportOpen ? "rotate-180" : ""}`}
                  aria-hidden="true"
                />
              </button>
              {mobileSupportOpen && (
                <ul className="mt-1 space-y-1 pl-4">
                  {SUPPORT_LINKS.map((item) => (
                    <li key={item.label}>
                      <Link
                        to={item.to}
                        onClick={closeAll}
                        className="block rounded px-2.5 py-1.5 text-sm hover:bg-secondary"
                      >
                        {item.label}
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </div>

            <div className="flex flex-col gap-2 border-t pt-3">
              <Button asChild className="w-full">
                <Link to="/register" onClick={closeAll}>
                  Sign Up
                </Link>
              </Button>
              <Button asChild variant="outline" className="w-full">
                <Link to="/login" onClick={closeAll}>
                  Log In
                </Link>
              </Button>
            </div>
          </div>
        </nav>
      )}
    </header>
  );
}
