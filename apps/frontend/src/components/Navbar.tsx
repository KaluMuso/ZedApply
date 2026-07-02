"use client";

import { useState, useEffect } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useAuth } from "@/lib/auth";
import { profile as profileApi, subscription as subscriptionApi } from "@/lib/api";
import { useTheme } from "@/components/ThemeProvider";
import { Logo } from "@/components/ui/Logo";
import { Icon } from "@/components/ui/Icon";
import { buttonVariants } from "@/components/ui/button";
import { UserMenuDropdown, UserMenuTrigger } from "@/components/nav/UserMenuDropdown";
import { formatTierNavSubtitle } from "@/lib/tier-display";
import { AUTH_GET_STARTED } from "@/lib/auth-paths";
import { InterviewPrepNav } from "@/components/nav/InterviewPrepNav";
import { NotificationBell } from "@/components/NotificationBell";
import { showMobileAppShell } from "@/lib/mobile-nav";
import { settingsPath } from "@/app/settings/settings-nav";
import { cn } from "@/lib/utils";

type NavProfile = {
  fullName: string;
  tierSubtitle: string;
  subscriptionTier: string;
  showAdmin: boolean;
};

type NavLink = {
  href: string;
  label: string;
  authOnly?: boolean;
  guestOnly?: boolean;
};

const SIGNED_IN_LINKS: NavLink[] = [
  { href: "/jobs", label: "Jobs" },
  { href: "/internships", label: "Internships" },
  { href: "/tenders", label: "Tenders" },
  { href: "/matches", label: "Matches" },
  { href: "/applications", label: "Applications", authOnly: true },
  { href: "/pricing", label: "Pricing" },
];

const SIGNED_OUT_LINKS: NavLink[] = [
  { href: "/jobs", label: "Jobs" },
  { href: "/internships", label: "Internships" },
  { href: "/tenders", label: "Tenders" },
  { href: "/matches", label: "Matches" },
  { href: "/pricing", label: "Pricing" },
  { href: AUTH_GET_STARTED, label: "Get started", guestOnly: true },
];

export function Navbar() {
  const [menuOpen, setMenuOpen] = useState(false);
  const [scrolled, setScrolled] = useState(false);
  const [dropdownOpen, setDropdownOpen] = useState(false);
  const [isMobile, setIsMobile] = useState(false);
  const { isAuthenticated, isLoading, logout, token } = useAuth();
  const [navProfile, setNavProfile] = useState<NavProfile | null>(null);
  const [subscriptionTier, setSubscriptionTier] = useState<string | null>(null);
  const { dark, toggle } = useTheme();
  const pathname = usePathname();
  const isAdminRoute = pathname?.startsWith("/admin");
  
  // Load cached profile on mount to avoid hydration mismatch
  useEffect(() => {
    try {
      const cached = localStorage.getItem("zed_cv_nav_profile");
      if (cached) {
        setNavProfile(JSON.parse(cached));
      }
    } catch (e) {}
  }, []);
  
  // Only show mobile app shell on actual mobile devices, not desktop
  const mobileAppShell = isMobile && showMobileAppShell(pathname, isAuthenticated);

  const showInterviewPrep = isAuthenticated;

  useEffect(() => {
    // Check if we're on mobile on initial load
    const checkMobile = () => {
      setIsMobile(window.innerWidth < 1024);
    };
    
    checkMobile();
    
    // Listen for resize changes
    window.addEventListener("resize", checkMobile);
    return () => window.removeEventListener("resize", checkMobile);
  }, []);

  useEffect(() => {
    const handleScroll = () => setScrolled(window.scrollY > 10);
    window.addEventListener("scroll", handleScroll, { passive: true });
    return () => window.removeEventListener("scroll", handleScroll);
  }, []);

  useEffect(() => {
    setMenuOpen(false);
    setDropdownOpen(false);
  }, [pathname]);

  useEffect(() => {
    if (!token) {
      setNavProfile(null);
      setSubscriptionTier(null);
      localStorage.removeItem("zed_cv_nav_profile");
      return;
    }
    Promise.all([
      profileApi.get(token),
      subscriptionApi.get(token).catch(() => null),
    ])
      .then(([profile, sub]) => {
        const fullName =
          profile.full_name?.trim() ||
          profile.email?.split("@")[0] ||
          "Your account";
        const tierSubtitle = formatTierNavSubtitle(
          profile.subscription_tier,
          sub?.matches_used,
          sub?.matches_limit,
        );
        setSubscriptionTier(profile.subscription_tier);
        const profileData = {
          fullName,
          tierSubtitle,
          subscriptionTier: profile.subscription_tier,
          showAdmin: profile.role === "admin" || profile.role === "superadmin",
        };
        setNavProfile(profileData);
        localStorage.setItem("zed_cv_nav_profile", JSON.stringify(profileData));
      })
      .catch(() => {
        // Keep cached profile if network fails temporarily
      });
  }, [token]);

  const navLinks = isAuthenticated ? SIGNED_IN_LINKS : SIGNED_OUT_LINKS;
  const visibleNavLinks = navLinks.filter((link) => {
    if (link.authOnly && !isAuthenticated) return false;
    if (link.guestOnly && isAuthenticated) return false;
    return true;
  });

  const displayName = navProfile?.fullName ?? "Account";

  const linkActive = (href: string) =>
    pathname === href || pathname.startsWith(`${href}/`);

  const navSurface = scrolled
    ? "color-mix(in srgb, var(--surface) 85%, transparent)"
    : "var(--surface)";

  if (mobileAppShell) {
    return (
      <>
        <div className="chevron-strip hidden lg:block" />
        <nav
          className="sticky top-0 z-50 lg:hidden transition-all duration-200"
          style={{
            background: navSurface,
            backdropFilter: scrolled ? "blur(16px) saturate(180%)" : "none",
            borderBottom: "1px solid var(--line)",
          }}
          aria-label="Site header"
        >
          <div className="mx-auto flex h-12 max-w-[1280px] items-center justify-between px-4">
            <Link href="/matches" className="shrink-0" aria-label="ZedApply home">
              <Logo size={26} />
            </Link>
            {isAuthenticated ? <NotificationBell /> : null}
          </div>
        </nav>
        <div className="chevron-strip lg:hidden" />
      </>
    );
  }

  return (
    <>
      <div className="chevron-strip" />
      <nav
        className="sticky top-0 z-50 transition-all duration-200"
        style={{
          background: navSurface,
          backdropFilter: scrolled ? "blur(16px) saturate(180%)" : "none",
          borderBottom: "1px solid var(--line)",
        }}
      >
        <div className="max-w-[1280px] mx-auto px-6 h-[64px] flex items-center justify-between">
          <Link href={isAdminRoute ? "/admin/overview" : "/"} className="shrink-0 flex items-center gap-2">
            <Logo size={28} />
            {isAdminRoute && (
              <span className="font-display font-medium text-lg hidden sm:inline-block">Admin</span>
            )}
          </Link>

          <div className="hidden lg:flex items-center gap-8">
            {visibleNavLinks
              .filter((link) => link.href !== "/auth" && link.href !== AUTH_GET_STARTED)
              .map((link) => (
                <Link
                  key={link.href}
                  href={link.href}
                  className={`nav-link ${linkActive(link.href) ? "active" : ""}`}
                >
                  {link.label}
                </Link>
              ))}
            {showInterviewPrep ? (
              <InterviewPrepNav subscriptionTier={subscriptionTier} />
            ) : null}
          </div>

          <div className="hidden lg:flex items-center gap-3">
            {isAuthenticated ? <NotificationBell /> : null}
            <button
              onClick={toggle}
              className="w-9 h-9 rounded-lg flex items-center justify-center transition-colors"
              style={{
                border: "1px solid var(--line-2)",
                color: "var(--muted)",
              }}
              aria-label="Toggle dark mode"
              title="Toggle dark mode"
            >
              <Icon name={dark ? "sun" : "moon"} size={16} />
            </button>

            {isLoading ? (
              <div className="w-10 h-10 rounded-full animate-pulse" style={{ background: "var(--bg-2)" }} />
            ) : isAuthenticated ? (
              <div className="relative">
                <UserMenuTrigger
                  displayName={displayName}
                  open={dropdownOpen}
                  onToggle={() => setDropdownOpen(!dropdownOpen)}
                />
                {dropdownOpen ? (
                  <>
                    <div
                      className="fixed inset-0 z-40"
                      onClick={() => setDropdownOpen(false)}
                      aria-hidden
                    />
                    <UserMenuDropdown
                      displayName={displayName}
                      tierSubtitle={navProfile?.tierSubtitle ?? ""}
                      subscriptionTier={navProfile?.subscriptionTier ?? subscriptionTier}
                      showAdmin={navProfile?.showAdmin}
                      onClose={() => setDropdownOpen(false)}
                      onSignOut={logout}
                    />
                  </>
                ) : null}
              </div>
            ) : (
              <div className="flex items-center gap-4 ml-2">
                <Link
                  href="/auth"
                  className={`nav-link ${linkActive("/auth") ? "active" : ""}`}
                >
                  Sign in
                </Link>
                <Link
                  href={AUTH_GET_STARTED}
                  className={cn(buttonVariants({ variant: "default", size: "sm" }), "px-4")}
                >
                  Get started
                </Link>
              </div>
            )}
          </div>

          <div className="flex items-center gap-3 lg:hidden">
            {isLoading ? (
              <div className="w-20 h-9 rounded-md animate-pulse" style={{ background: "var(--bg-2)" }} />
            ) : !isAuthenticated ? (
              <Link
                href={AUTH_GET_STARTED}
                className={cn(buttonVariants({ variant: "default", size: "sm" }), "px-3")}
              >
                Get started
              </Link>
            ) : null}
            <button
              onClick={() => setMenuOpen(!menuOpen)}
              className="touch-target flex items-center justify-center"
              aria-label="Toggle menu"
              style={{ color: "var(--ink)" }}
            >
              <Icon name={menuOpen ? "x" : "menu"} size={24} />
            </button>
          </div>
        </div>

        {menuOpen ? (
          <div
            className="lg:hidden fixed inset-0 top-[70px] z-40 overflow-y-auto"
            style={{ background: "var(--surface)" }}
          >
            <div className="flex flex-col p-6 gap-2">
              {visibleNavLinks
                .filter((link) => link.href !== "/auth" && link.href !== AUTH_GET_STARTED)
                .map((link) => (
                  <Link
                    key={link.href}
                    href={link.href}
                    onClick={() => setMenuOpen(false)}
                    className="font-display text-3xl py-3 transition-colors"
                    style={{
                      color: linkActive(link.href) ? "var(--green-700)" : "var(--ink)",
                      borderBottom: "1px solid var(--line)",
                    }}
                  >
                    {link.label}
                  </Link>
                ))}
              {showInterviewPrep ? (
                <InterviewPrepNav
                  variant="stacked"
                  subscriptionTier={subscriptionTier}
                  onNavigate={() => setMenuOpen(false)}
                />
              ) : null}

              <div className="mt-6 flex flex-col gap-3">
                <button
                  type="button"
                  onClick={toggle}
                  className={cn(buttonVariants({ variant: "ghost" }), "w-full justify-center gap-2")}
                >
                  <Icon name={dark ? "sun" : "moon"} size={16} />
                  {dark ? "Light Mode" : "Dark Mode"}
                </button>

                {isAuthenticated ? (
                  <>
                    {navProfile ? (
                      <div
                        className="px-3 py-3 rounded-xl mb-1"
                        style={{ background: "var(--bg-2)", border: "1px solid var(--line)" }}
                      >
                        <div className="font-semibold">{navProfile.fullName}</div>
                        <div className="text-sm" style={{ color: "var(--muted)" }}>
                          {navProfile.tierSubtitle}
                        </div>
                      </div>
                    ) : null}
                    <Link
                      href="/dashboard"
                      onClick={() => setMenuOpen(false)}
                      className={cn(buttonVariants({ variant: "ghost" }), "w-full justify-start gap-2")}
                    >
                      <Icon name="home" size={16} /> Dashboard
                    </Link>
                    <div
                      className="px-3 py-2 rounded-xl"
                      style={{ background: "var(--bg-2)", border: "1px solid var(--line)" }}
                    >
                      <div
                        className="text-[10px] font-semibold uppercase tracking-wider mb-1"
                        style={{ color: "var(--muted)" }}
                      >
                        Notifications
                      </div>
                      <div className="flex flex-col gap-1">
                        <Link
                          href="/matches"
                          onClick={() => setMenuOpen(false)}
                          className={cn(
                            buttonVariants({ variant: "ghost" }),
                            "w-full justify-start gap-2 h-9",
                          )}
                        >
                          <Icon name="sparkle" size={16} /> Match digests
                        </Link>
                        <Link
                          href="/settings/notifications"
                          onClick={() => setMenuOpen(false)}
                          className={cn(
                            buttonVariants({ variant: "ghost" }),
                            "w-full justify-start gap-2 h-9",
                          )}
                        >
                          <Icon name="bell" size={16} /> Channel preferences
                        </Link>
                        <Link
                          href="/settings/billing"
                          onClick={() => setMenuOpen(false)}
                          className={cn(
                            buttonVariants({ variant: "ghost" }),
                            "w-full justify-start gap-2 h-9",
                          )}
                        >
                          <Icon name="file" size={16} /> Invoices & billing
                        </Link>
                      </div>
                    </div>
                    <Link
                      href={settingsPath("account")}
                      onClick={() => setMenuOpen(false)}
                      className={cn(buttonVariants({ variant: "ghost" }), "w-full justify-start gap-2")}
                    >
                      <Icon name="settings" size={16} /> Settings
                    </Link>
                    <button
                      type="button"
                      onClick={() => {
                        logout();
                        setMenuOpen(false);
                      }}
                      className={cn(buttonVariants({ variant: "ghost" }), "w-full")}
                      style={{ color: "var(--danger)" }}
                    >
                      Sign out
                    </button>
                  </>
                ) : null}
              </div>
            </div>
          </div>
        ) : null}
      </nav>
    </>
  );
}
