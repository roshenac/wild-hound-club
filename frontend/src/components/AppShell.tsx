import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { MyAvatar } from "@/components/MyAvatar";
import { Compass, Info, ShoppingBag, Mountain, Plus, Settings, Shield, LogOut, Dog as DogIcon, ChevronDown, Users, Award } from "lucide-react";
import { NotificationBell } from "@/components/NotificationBell";
import { DeletionPending, OfflineSync } from "@/components/OfflineSync";
import { BrandMark } from "@/components/BrandMark";
import { LegalLinks } from "@/pages/Legal";
import { DogAvatar } from "@/components/DogAvatar";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { useActiveDog, useConfig, useMe } from "@/lib/hooks";
import { endSession } from "@/lib/session";
import { cn } from "@/lib/utils";

// Primary sections (Train / Connect / Explore / Progress / About) with their sub-pages.
export const SECTIONS = [
  {
    key: "train", label: "Train", icon: Compass, to: "/",
    match: (p: string) => p === "/" || p.startsWith("/skills") || p.startsWith("/logged"),
    tabs: [{ to: "/", label: "Dashboard", end: true }, { to: "/skills", label: "14 Skills" }, { to: "/logged", label: "Training Logs" }],
  },
  {
    key: "connect", label: "Connect", icon: Users, to: "/connect",
    match: (p: string) => p.startsWith("/connect"),
    tabs: [{ to: "/connect", label: "Training Pods", end: true }, { to: "/connect/pack", label: "Find Your Pack" }],
  },
  {
    key: "explore", label: "Explore", icon: Mountain, to: "/booking",
    match: (p: string) => p.startsWith("/booking") || p.startsWith("/explore"),
    tabs: [{ to: "/booking", label: "Walks", short: "Walks" }, { to: "/explore", label: "Adventures", end: true }, { to: "/explore/packing", label: "Packing List", short: "Packing" }],
  },
  {
    key: "progress", label: "Progress", icon: Award, to: "/rewards",
    match: (p: string) => p.startsWith("/rewards") || p.startsWith("/progress"),
    tabs: [{ to: "/rewards", label: "Points & Rewards" }, { to: "/progress/passport", label: "Adventure Passport" }],
  },
  { key: "about", label: "About", icon: Info, to: "/about", match: (p: string) => p.startsWith("/about"), tabs: [] },
];

const SHOP_SECTION = {
  key: "shop", label: "Shop", icon: ShoppingBag, to: "/shop",
  match: (p: string) => p.startsWith("/shop"),
  tabs: [{ to: "/shop", label: "Shop", end: true }, { to: "/shop/orders", label: "My orders" }],
};
type AppSection = (typeof SECTIONS)[number] | typeof SHOP_SECTION;

function SectionTabs({ sections }: { sections: AppSection[] }) {
  const { pathname } = useLocation();
  const section = sections.find((s) => s.match(pathname));
  if (!section || section.tabs.length === 0 || pathname.split("/").length > 3) return null;
  return (
    <div className="-mx-3 mb-4 overflow-x-auto px-3 sm:-mx-4 sm:mb-5 sm:px-4 md:mx-0 md:px-0" data-testid={`section-tabs-${section.key}`}>
      <div className="flex w-max gap-1 rounded-full border border-tan bg-white p-1">
        {section.tabs.map((t) => (
          <NavLink
            key={t.to}
            to={t.to}
            end={"end" in t ? t.end : false}
            data-testid={`section-tab-${t.to.replace(/\//g, "-").replace(/^-$/, "-dashboard")}`}
            className={({ isActive }) =>
              cn("rounded-full px-3 py-1.5 text-sm font-medium whitespace-nowrap sm:px-3.5 text-sage transition-colors hover:text-forest", isActive && "bg-forest text-cream hover:text-cream")
            }
          >
            {"short" in t && t.short ? (<><span className="sm:hidden">{t.short}</span><span className="hidden sm:inline">{t.label}</span></>) : t.label}
          </NavLink>
        ))}
      </div>
    </div>
  );
}

function DogSwitcher() {
  const { dogs, activeDog, setActiveDogId } = useActiveDog();
  const navigate = useNavigate();
  if (dogs.length === 0) return null;
  return (
    <div className="flex min-w-0 items-center gap-1.5">
      <div className="flex min-w-0 items-center gap-1 overflow-x-auto" aria-label="Choose dog">
        {dogs.map((dog) => (
          <button
            key={dog.id}
            type="button"
            aria-current={dog.id === activeDog?.id ? "true" : undefined}
            data-testid={`dog-switcher-option-${dog.id}`}
            onClick={() => setActiveDogId(dog.id)}
            className={cn(
              "flex shrink-0 items-center gap-1.5 rounded-full border py-1 pr-2.5 pl-1 text-xs font-medium transition-colors sm:gap-2 sm:pr-3 sm:text-sm",
              dog.id === activeDog?.id ? "border-forest bg-moss-soft text-forest" : "border-tan bg-white text-sage hover:bg-cream",
            )}
          >
            <DogAvatar dog={dog} className="size-7" />
            <span className="max-w-[4.5rem] truncate sm:max-w-[7rem]">{dog.name}</span>
          </button>
        ))}
      </div>
      <DropdownMenu>
        <DropdownMenuTrigger
          data-testid="dog-switcher-manage-trigger"
          aria-label="Add or manage dogs"
          className="flex size-9 shrink-0 items-center justify-center rounded-full border border-tan bg-white text-forest transition-colors hover:bg-cream focus-visible:ring-2 focus-visible:ring-forest"
        >
          <Plus className="size-4" aria-hidden />
          <ChevronDown className="-ml-1 size-3 text-sage" aria-hidden />
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end" className="w-48">
          <DropdownMenuGroup>
            <DropdownMenuLabel>Dogs</DropdownMenuLabel>
            <DropdownMenuItem data-testid="dog-switcher-manage" onClick={() => navigate("/dogs")}>
              <DogIcon className="size-4" /> Add or manage dogs
            </DropdownMenuItem>
          </DropdownMenuGroup>
        </DropdownMenuContent>
      </DropdownMenu>
    </div>
  );
}

function isDogSpecificPath(pathname: string) {
  return pathname.startsWith("/dogs")
    || pathname.startsWith("/skills")
    || pathname.startsWith("/explore")
    || pathname.startsWith("/progress/passport");
}

function AccountMenu() {
  const { data: me } = useMe();
  const navigate = useNavigate();
  return (
    <DropdownMenu>
      <DropdownMenuTrigger
        data-testid="account-menu-trigger"
        aria-label="Account menu"
        className="rounded-full transition-transform hover:scale-105 focus-visible:ring-2 focus-visible:ring-forest focus-visible:ring-offset-2"
      >
        <MyAvatar />
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-56">
        <DropdownMenuGroup>
          <DropdownMenuLabel className="truncate">{me?.email ?? "Account"}</DropdownMenuLabel>
        </DropdownMenuGroup>
        <DropdownMenuItem data-testid="menu-account" onClick={() => navigate("/account")}>
          <Settings className="size-4" /> My account
        </DropdownMenuItem>
        <DropdownMenuItem data-testid="menu-dogs" onClick={() => navigate("/dogs")}>
          <DogIcon className="size-4" /> My dogs
        </DropdownMenuItem>
        {me?.role === "admin" && (
          <DropdownMenuItem data-testid="menu-admin" onClick={() => navigate("/admin")}>
            <Shield className="size-4" /> Admin dashboard
          </DropdownMenuItem>
        )}
        <DropdownMenuSeparator />
        <DropdownMenuItem data-testid="menu-sign-out" onClick={() => void endSession("/sign-in")}>
          <LogOut className="size-4" /> Sign out
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

export default function AppShell() {
  const { pathname } = useLocation();
  const { data: me } = useMe();
  const { data: cfg } = useConfig();
  const coreSections = SECTIONS.map((section) => section.key === "explore" && !cfg?.adventures_visible
    ? { ...section, tabs: section.tabs.filter((tab) => tab.to !== "/explore") }
    : section);
  const sections: AppSection[] = cfg?.shop_visible ? [...coreSections, SHOP_SECTION] : coreSections;
  const hidden = !!me?.deletion_scheduled_for;
  return (
    <div className="min-h-dvh bg-canvas">
      <header className="sticky top-0 z-30 border-b border-tan/80 bg-canvas/85 backdrop-blur-md">
        <div className="mx-auto flex h-14 max-w-[1120px] items-center gap-2 px-3 sm:h-16 sm:gap-4 sm:px-4 md:px-6">
          <Link to="/" className="flex items-center gap-2.5" data-testid="brand-home-link">
            <BrandMark />
            <span className="hidden font-heading text-lg whitespace-nowrap text-forest min-[440px]:inline md:text-xl">Wild Hound Club</span>
          </Link>
          <nav className="ml-6 hidden items-center gap-1 lg:flex" aria-label="Main">
            {sections.map((n) => (
              <Link
                key={n.key}
                to={n.to}
                data-testid={`nav-desktop-${n.key}`}
                className={cn(
                  "rounded-lg px-3 py-2 text-sm font-semibold tracking-wide text-sage uppercase transition-colors hover:bg-cream/70 hover:text-forest",
                  n.match(pathname) && "bg-cream text-forest",
                )}
              >
                {n.label}
              </Link>
            ))}
          </nav>
          <div className="ml-auto flex items-center gap-1.5 sm:gap-2">
            {isDogSpecificPath(pathname) && <DogSwitcher />}
            <NotificationBell />
            <AccountMenu />
          </div>
        </div>
      </header>

      <main className="mx-auto min-w-0 max-w-[1120px] px-3 pt-4 pb-24 sm:px-4 sm:pt-5 md:px-6 md:pt-6 lg:pb-16">
        <OfflineSync />
        {hidden && me ? (
          <DeletionPending me={me} />
        ) : (
          <>
            <SectionTabs sections={sections} />
            <Outlet />
          </>
        )}
        <footer className="mt-8 flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-tan/70 pt-4 pb-16 text-xs text-sage sm:mt-12 lg:pb-4" data-testid="app-footer">
          <span>© {new Date().getFullYear()} Wild Hound Club</span>
          <LegalLinks className="ml-auto" />
        </footer>
      </main>

      <nav
        aria-label="Main"
        className="pb-safe fixed inset-x-0 bottom-0 z-30 border-t border-tan bg-white/95 backdrop-blur-md lg:hidden"
      >
        <ul className="mx-auto grid max-w-xl grid-cols-5">
          {sections.map((n) => {
            const isActive = n.match(pathname);
            return (
              <li key={n.key}>
                <Link
                  to={n.to}
                  data-testid={`nav-mobile-${n.key}`}
                  className={cn("flex flex-col items-center gap-0.5 py-2 text-[10px] font-medium text-sage transition-colors sm:gap-1 sm:py-2.5 sm:text-[11px]", isActive && "text-forest")}
                >
                  <span className={cn("flex h-7 w-10 items-center justify-center rounded-full transition-colors sm:w-11", isActive && "bg-cream")}>
                    <n.icon className="size-[18px]" strokeWidth={isActive ? 2.2 : 1.7} aria-hidden />
                  </span>
                  {n.label}
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>
    </div>
  );
}
