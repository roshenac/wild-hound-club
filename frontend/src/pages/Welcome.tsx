import { Link } from "react-router-dom";
import { buttonVariants } from "@/components/ui/button";
import { PageHeader, Panel } from "@/components/ui-kit";
import { useMe } from "@/lib/hooks";
import { cn } from "@/lib/utils";

const steps = [
  { title: "Add your dog", body: "Create a profile for your hound with their name, breed and a photo.", to: "/dogs", action: "Add your dog" },
  { title: "Start your first skill", body: "Loose-Lead Legends is free. Begin with Level 1 – Foundation and work at your own pace.", to: "/skills/loose-lead-legends", action: "Explore the skill" },
  { title: "Log your practice", body: "Record each session to build your dog's training history and earn progress.", to: "/logged", action: "Log a session" },
  { title: "Join a hill walk", body: "Book a structured walk to explore together and practise in a new setting.", to: "/booking", action: "View walks" },
  { title: "Find your pack", body: "Opt in to monthly matching to meet nearby owners whose dogs are a good fit.", to: "/connect/pack", action: "Meet your pack" },
];

export default function Welcome() {
  const { data: me } = useMe();
  const firstName = me?.first_name?.trim();

  return (
    <div className="mx-auto max-w-3xl space-y-5" data-testid="welcome-message">
      <PageHeader title={`Welcome to the pack${firstName ? `, ${firstName}` : ""}!`}
        intro="We're so glad you and your hound are here. Here's a friendly guide to getting started." />
      <Panel className="bg-gradient-to-br from-white to-cream/60">
        <p className="text-sm leading-relaxed text-sage">
          Wild Hound Club helps you build good habits together, celebrate every bit of progress and find friendly local walks.
          You can take things one step at a time; your dog's profile keeps their skills and practice in one place.
        </p>
        <ol className="mt-5 grid gap-3">
          {steps.map((step, index) => (
            <li key={step.title} className="rounded-xl border border-tan bg-white p-4">
              <div className="flex items-start gap-3">
                <span className="flex size-7 shrink-0 items-center justify-center rounded-full bg-forest text-sm font-semibold text-cream">{index + 1}</span>
                <div className="min-w-0 flex-1">
                  <h2 className="font-semibold text-forest">{step.title}</h2>
                  <p className="mt-1 text-sm leading-relaxed text-sage">{step.body}</p>
                  <Link to={step.to} className={cn(buttonVariants({ variant: "outline", size: "sm" }), "mt-3")}>
                    {step.action}
                  </Link>
                </div>
              </div>
            </li>
          ))}
        </ol>
        <p className="mt-5 font-heading text-forest">Happy trails,<br />The Wild Hound Club team</p>
        <Link to="/" className={cn(buttonVariants(), "mt-4")} data-testid="welcome-open-home">
          Open Wild Hound Club
        </Link>
      </Panel>
    </div>
  );
}
