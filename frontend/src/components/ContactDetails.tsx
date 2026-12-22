const CONTACT_EMAIL = "wildhoundclub@hotmail.com";

export function ContactDetails() {
  return (
    <p className="text-sm text-sage">
      Email us at{" "}
      <a className="font-semibold text-forest underline underline-offset-2" href={`mailto:${CONTACT_EMAIL}`}>
        {CONTACT_EMAIL}
      </a>
    </p>
  );
}
