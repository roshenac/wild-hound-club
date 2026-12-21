import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { CheckCircle2, Send } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { apiPost, errorMessage } from "@/lib/api";
import { useMe } from "@/lib/hooks";
import type { ContactIn, ContactOut, ContactTopic } from "@/lib/types";

const MIN = 10;

const TOPICS: Record<ContactTopic, string> = {
  general: "General question", membership: "Membership", booking: "Walks & bookings", shop: "Shop order", training: "Training & skills", other: "Other",
};

/** Contact form on About & FAQ — sent to the Wild Hound Club inbox. */
export function ContactForm() {
  const { data: me } = useMe();
  const [f, setF] = useState<ContactIn>({ name: "", email: "", topic: "general", message: "" });
  const name = f.name || (me ? `${me.first_name} ${me.last_name}`.trim() : "");
  const email = f.email || me?.email || "";
  const [sent, setSent] = useState(false);
  const left = f.message.trim().length;
  const short = left < MIN;
  const send = useMutation({
    mutationFn: () => apiPost<ContactOut>("/contact", { ...f, name, email }),
    onSuccess: () => { setSent(true); setF({ name: "", email: "", topic: "general", message: "" }); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  if (sent)
    return (
      <div className="mt-2 flex items-start gap-3 rounded-xl bg-moss-soft/60 p-4 text-forest" data-testid="contact-sent">
        <CheckCircle2 className="mt-0.5 size-5 shrink-0" />
        <div>
          <b>Thanks — your message has been sent.</b>
          <p className="text-sm text-sage">We'll reply to {email} as soon as we can.</p>
          <Button size="sm" variant="ghost" className="mt-1 -ml-2" onClick={() => setSent(false)} data-testid="contact-send-another">Send another message</Button>
        </div>
      </div>
    );
  return (
    <form className="mt-2 grid gap-3" onSubmit={(e) => { e.preventDefault(); send.mutate(); }} data-testid="contact-form">
      <p>Questions about training, membership, walks or an order? Send us a message and we'll get back to you by email.</p>
      <div className="grid gap-3 sm:grid-cols-2">
        <div className="grid gap-1.5">
          <Label htmlFor="contact-name">Your name</Label>
          <Input id="contact-name" required maxLength={80} value={name} onChange={(e) => setF({ ...f, name: e.target.value })} data-testid="contact-name-input" />
        </div>
        <div className="grid gap-1.5">
          <Label htmlFor="contact-email">Email for our reply</Label>
          <Input id="contact-email" type="email" required maxLength={200} value={email} onChange={(e) => setF({ ...f, email: e.target.value })} data-testid="contact-email-input" />
        </div>
      </div>
      <div className="grid gap-1.5">
        <Label>Topic</Label>
        <Select value={f.topic} onValueChange={(v: string) => setF({ ...f, topic: v as ContactTopic })}>
          <SelectTrigger className="w-full sm:w-64" data-testid="contact-topic-select"><SelectValue>{(v) => TOPICS[v as ContactTopic]}</SelectValue></SelectTrigger>
          <SelectContent>
            {(Object.keys(TOPICS) as ContactTopic[]).map((k) => <SelectItem key={k} value={k}>{TOPICS[k]}</SelectItem>)}
          </SelectContent>
        </Select>
      </div>
      <div className="grid gap-1.5">
        <Label htmlFor="contact-message">Message</Label>
        <Textarea id="contact-message" required maxLength={3000} rows={5} placeholder="How can we help? (at least 10 characters)" value={f.message}
          aria-describedby="contact-message-hint" onChange={(e) => setF({ ...f, message: e.target.value })} data-testid="contact-message-input" />
        <div className="flex justify-between gap-3 text-[11px]">
          <span id="contact-message-hint" className={short && f.message.length > 0 ? "font-semibold text-[#8A6418]" : "text-sage"} data-testid="contact-message-hint">
            {short ? (f.message.length ? `${MIN - left} more character${MIN - left === 1 ? "" : "s"} needed` : `Minimum ${MIN} characters`) : "Looks good"}
          </span>
          <span className="text-sage">{f.message.length}/3000</span>
        </div>
      </div>
      <Button type="submit" className="w-fit" disabled={send.isPending || short || !name.trim() || !email} data-testid="contact-submit-button">
        <Send className="size-4" /> {send.isPending ? "Sending…" : "Send message"}
      </Button>
    </form>
  );
}
