import { Link, NavLink, Outlet, useNavigate } from "react-router-dom";
import { Award, CalendarDays, Compass, Home, Info, NotebookPen, Plus, Settings, Shield, LogOut, Dog as DogIcon, ChevronDown } from "lucide-react";
import { BrandMark } from "@/components/BrandMark";
import { DogAvatar } from "@/components/DogAvatar";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { useActiveDog, useMe } from "@/lib/hooks";
import { endSession } from "@/lib/session";
import { cn } from "@/lib/utils";

export const NAV = [
  { to: "/", label: "Home", icon: Home, end: true },
  { to: "/skills", label: "Skills", icon: Compass },
  { to: "/rewards", label: "Rewards", icon: Award },
  { to: "/booking", label: "Booking", icon: CalendarDays },
  { to: "/logged", label: "Logged", icon: NotebookPen },
  { to: "/about", label: "About", icon: Info },
];

function DogSwitcher() {
  const { dogs, activeDog, setActiveDogId } = useActiveDog();
  const navigate = useNavigate();
  return (
    <DropdownMenu>
      <DropdownMenuTrigger
        data-testid="dog-switcher-trigger"
        className="flex items-center gap-2 rounded-full border border-tan bg-white py-1 pr-3 pl-1 text-sm font-medium text-forest transition-colors hover:bg-cream focus-visible:ring-2 focus-visible:ring-forest"
      >
        <DogAvatar dog={activeDog} className="size-7" />
        <span className="max-w-[7rem] truncate">{activeDog?.name ?? "Add a dog"}</span>
        <ChevronDown className="size-3.5 text-sage" aria-hidden />
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-56">
        <DropdownMenuLabel>Your dogs</DropdownMenuLabel>
        {dogs.map((d) => (
          <DropdownMenuItem key={d.id} data-testid={`dog-switcher-option-${d.id}`} onClick={() => setActiveDogId(d.id)}>
            <DogAvatar dog={d} className="size-6" />
            <span className={cn("truncate", d.id === activeDog?.id && "font-semibold")}>{d.name}</span>
          </DropdownMenuItem>
        ))}
        <DropdownMenuSeparator />
        <DropdownMenuItem data-testid="dog-switcher-manage" onClick={() => navigate("/dogs")}>
          <Plus className="size-4" /> Add or manage dogs
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

function AccountMenu() {
  const { data: me } = useMe();
  const navigate = useNavigate();
  const initials = ((me?.first_name?.[0] ?? "") + (me?.last_name?.[0] ?? "")).toUpperCase() || (me?.email?.[0]?.toUpperCase() ?? "•");
  return (
    <DropdownMenu>
      <DropdownMenuTrigger
        data-testid="account-menu-trigger"
        aria-label="Account menu"
        className="flex size-9 items-center justify-center rounded-full bg-forest text-xs font-semibold text-cream transition-transform hover:scale-105 focus-visible:ring-2 focus-visible:ring-forest focus-visible:ring-offset-2"
      >
        {initials}
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-56">
        <DropdownMenuLabel className="truncate">{me?.email ?? "Account"}</DropdownMenuLabel>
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
  return (
    <div className="min-h-dvh bg-canvas">
      <header className="sticky top-0 z-30 border-b border-tan/80 bg-canvas/85 backdrop-blur-md">
        <div className="mx-auto flex h-16 max-w-[1120px] items-center gap-4 px-4 md:px-6">
          <Link to="/" className="flex items-center gap-2.5" data-testid="brand-home-link">
            <BrandMark />
            <span className="hidden font-heading text-lg whitespace-nowrap text-forest min-[440px]:inline md:text-xl">Wild Hound Club</span>
          </Link>
          <nav className="ml-6 hidden items-center gap-1 lg:flex" aria-label="Main">
            {NAV.map((n) => (
              <NavLink
                key={n.to}
                to={n.to}
                end={n.end}
                data-testid={`nav-desktop-${n.label.toLowerCase()}`}
                className={({ isActive }) =>
                  cn(
                    "rounded-lg px-3 py-2 text-sm font-medium text-sage transition-colors hover:bg-cream/70 hover:text-forest",
                    isActive && "bg-cream text-forest",
                  )
                }
              >
                {n.label}
              </NavLink>
            ))}
          </nav>
          <div className="ml-auto flex items-center gap-2">
            <DogSwitcher />
            <AccountMenu />
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-[1120px] px-4 pt-6 pb-28 md:px-6 lg:pb-16">
        <Outlet />
      </main>

      <nav
        aria-label="Main"
        className="pb-safe fixed inset-x-0 bottom-0 z-30 border-t border-tan bg-white/95 backdrop-blur-md lg:hidden"
      >
        <ul className="mx-auto grid max-w-xl grid-cols-6">
          {NAV.map((n) => (
            <li key={n.to}>
              <NavLink
                to={n.to}
                end={n.end}
                data-testid={`nav-mobile-${n.label.toLowerCase()}`}
                className={({ isActive }) =>
                  cn(
                    "flex flex-col items-center gap-1 py-2.5 text-[11px] font-medium text-sage transition-colors",
                    isActive && "text-forest",
                  )
                }
              >
                {({ isActive }) => (
                  <>
                    <span className={cn("flex h-7 w-11 items-center justify-center rounded-full transition-colors", isActive && "bg-cream")}>
                      <n.icon className="size-[18px]" strokeWidth={isActive ? 2.2 : 1.7} aria-hidden />
                    </span>
                    {n.label}
                  </>
                )}
              </NavLink>
            </li>
          ))}
        </ul>
      </nav>
    </div>
  );
}
