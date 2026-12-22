import { Link, useParams } from "react-router-dom";
import { BrandMark } from "@/components/BrandMark";

// DRAFT legal wording — the club owner must review it (ideally with a solicitor) and fill in the [placeholders].
export const TERMS_VERSION = "2026-12-21";
const BIZ = "[Business legal name]";
const EMAIL = "wildhoundclub@hotmail.com";
const ADDRESS = "[registered postal address]";
const UPDATED = "21 December 2026";

type Doc = { title: string; intro: string; sections: [string, React.ReactNode][] };

const DOCS: Record<string, Doc> = {
  privacy: {
    title: "Privacy Policy",
    intro: `How ${BIZ} ("Wild Hound Club", "we") collects and uses your personal data under the UK GDPR and the Data Protection Act 2018.`,
    sections: [
      ["Who we are", <>We are the data controller for the Wild Hound Club app at wildhound.com. Contact us at {EMAIL} or {ADDRESS}.</>],
      ["What we collect", <ul>
        <li><b>Account details</b> — name, email address and sign-in information.</li>
        <li><b>Dog profiles</b> — names, breeds, dates of birth, photos, training progress and practice logs.</li>
        <li><b>Dog health and behaviour notes</b> — temperament, behaviour notes, allergies, medication, conditions, microchip and insurance details you choose to add.</li>
        <li><b>Safety information</b> — emergency plan details (vet, emergency contact name and phone number, routes, parking, grid references, expected return time).</li>
        <li><b>Location</b> — your postcode for pack matching (only the area, e.g. BB7, is shown to your pack) and, only when you tap "use my location", your device's coordinates.</li>
        <li><b>Bookings, orders and payments</b> — what you book or buy, delivery address and payment status. Card details are handled by Stripe; we never see or store your full card number.</li>
        <li><b>Community content</b> — pack and pod messages, photos and reports.</li>
      </ul>],
      ["Why we use it (lawful basis)", <ul>
        <li>To provide the membership, training, bookings and shop you sign up for — <i>contract</i>.</li>
        <li>To keep dogs and people safe on walks, match packs safely and moderate reported content — <i>legitimate interests</i>.</li>
        <li>To keep financial records — <i>legal obligation</i>.</li>
        <li>Emergency contact details are about another person: please only add someone who is happy for you to share their name and number with us.</li>
      </ul>],
      ["Who we share it with", <ul>
        <li>Your pack or pod sees your first name, area, dogs and anything you choose to share (behaviour details only if you opt in).</li>
        <li>Service providers used by the club: hosting and database, payments (Stripe), and a weather service (which receives walk locations, not your identity). Sign-in, email and file storage are operated with the club's own software and infrastructure.</li>
        <li>We never sell your data or use it for third-party advertising.</li>
      </ul>],
      ["How long we keep it", <>We keep your data while your account is open. If you delete your account, it is scheduled for removal after a 30-day grace period (so you can change your mind) and then permanently deleted, except records we must keep by law, such as payment records (6 years).</>],
      ["Your rights", <>You can access, correct, export or delete your data, object to or restrict how we use it, and complain to the Information Commissioner's Office (ico.org.uk). You can download your data and delete your account from My Account, or email {EMAIL}.</>],
      ["Security", <>Data is sent over encrypted connections, access is limited to your account and the Wild Hound team, and administrators only see pack chat messages that have been reported.</>],
    ],
  },
  terms: {
    title: "Terms & Conditions",
    intro: `These terms apply when you use the Wild Hound Club app, buy a membership, book an event or order from the shop from ${BIZ}.`,
    sections: [
      ["Membership", <>Membership costs £35 per month and renews automatically until you cancel from My Account. It unlocks every training skill for all your dogs and free places on hill walks. Skills you unlock stay unlocked even if your membership later ends. Individual skill unlocks are a one-off £4.99 per dog.</>],
      ["Bookings and the 48-hour refund rule", <ul>
        <li>Hill walks are free for members and £25 per dog for non-members. Assessments are charged at the price shown when you book.</li>
        <li><b>If you cancel at least 48 hours before the start time, you get a full refund.</b> Cancellations less than 48 hours before the start, or not turning up, are not refunded.</li>
        <li>If we cancel an event (for example for unsafe weather), you get a full refund.</li>
        <li>Refunds go back to the original payment card and can take 5–10 working days to appear.</li>
      </ul>],
      ["Shop orders", <>Prices include VAT where applicable; delivery is charged at checkout. Under the Consumer Contracts Regulations you can cancel a shop order within 14 days of receiving it and return unused items for a refund. Faulty items will be replaced or refunded.</>],
      ["Your dog and safety", <ul>
        <li>You are responsible for your dog at all times, including on walks, pack meet-ups and assessments, and for having suitable insurance.</li>
        <li>Your dog must be fit for the planned activity. Tell us honestly about reactivity or health issues; we may decline a booking or ask you to leave an event if a dog is unsafe.</li>
        <li>Follow the Countryside Code (and the Scottish Outdoor Access Code in Scotland), keep dogs on a lead near livestock and ground-nesting birds, and pick up after your dog.</li>
        <li>Training content, packing lists, weather forecasts and emergency tools are guidance only and do not replace your own judgement or professional veterinary advice.</li>
      </ul>],
      ["Community", <>Be kind and respectful in packs and pods. Don't post anything illegal, abusive or that shares someone else's personal details. We may remove content or suspend accounts that break these rules.</>],
      ["Liability", <>Nothing in these terms limits our liability for death or personal injury caused by our negligence, fraud, or anything else that cannot be limited by law. Otherwise we are not liable for losses that were not foreseeable, or for loss or injury caused by your dog.</>],
      ["Changes and law", <>We may update these terms and will tell you about important changes. These terms are governed by the law of England and Wales. Questions: {EMAIL}.</>],
    ],
  },
  cookies: {
    title: "Cookie Notice",
    intro: "Wild Hound Club only uses cookies and on-device storage that are strictly necessary for the app to work, so we don't ask for cookie consent.",
    sections: [
      ["What we use", <ul>
        <li><b>Sign-in cookies</b> keep your first-party session secure.</li>
        <li><b>Payment cookies</b> set by Stripe on its checkout page, to process payments and prevent fraud.</li>
        <li><b>On-device storage</b> remembers your shop basket, your chosen dog, and keeps a copy of your progress, packing list and emergency plan so the app works offline.</li>
      </ul>],
      ["What we don't use", <>No advertising, tracking or analytics cookies. If that changes, we'll ask for your consent first.</>],
      ["Managing cookies", <>You can clear cookies and site data in your browser settings, but you'll be signed out and offline copies will be removed.</>],
    ],
  },
};

export function LegalLinks({ className }: { className?: string }) {
  return (
    <nav aria-label="Legal" className={className} data-testid="legal-links">
      <Link to="/legal/privacy" className="hover:underline" data-testid="legal-link-privacy">Privacy</Link>
      <span aria-hidden> · </span>
      <Link to="/legal/terms" className="hover:underline" data-testid="legal-link-terms">Terms</Link>
      <span aria-hidden> · </span>
      <Link to="/legal/cookies" className="hover:underline" data-testid="legal-link-cookies">Cookies</Link>
    </nav>
  );
}

export default function Legal() {
  const { doc = "privacy" } = useParams();
  const d = DOCS[doc] ?? DOCS.privacy;
  return (
    <div className="min-h-dvh bg-canvas">
      <header className="border-b border-tan/80 bg-canvas/90">
        <div className="mx-auto flex h-16 max-w-3xl items-center gap-3 px-4">
          <Link to="/" className="flex items-center gap-2.5" data-testid="legal-home-link">
            <BrandMark />
            <span className="font-heading text-lg text-forest">Wild Hound Club</span>
          </Link>
          <LegalLinks className="ml-auto text-sm text-sage" />
        </div>
      </header>
      <main className="mx-auto max-w-3xl px-4 py-10">
        <p className="mb-4 rounded-lg border border-dashed border-honey/50 bg-honey-soft px-3 py-2 text-xs text-honey" data-testid="legal-draft-banner">
          Draft wording — to be reviewed by Wild Hound Club before relying on it.
        </p>
        <h1 className="text-3xl font-semibold text-forest md:text-4xl" data-testid="legal-title">{d.title}</h1>
        <p className="mt-1 text-sm text-sage">Last updated {UPDATED}</p>
        <p className="mt-4 text-forest">{d.intro}</p>
        <div className="mt-6 grid gap-6 text-sm leading-relaxed text-forest [&_li]:mb-1.5 [&_ul]:list-disc [&_ul]:pl-5">
          {d.sections.map(([h, body]) => (
            <section key={h}>
              <h2 className="mb-1.5 font-heading text-xl">{h}</h2>
              <div className="text-forest/90">{body}</div>
            </section>
          ))}
        </div>
      </main>
    </div>
  );
}
