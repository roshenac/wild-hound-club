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
        <Textarea id="contact-message" required minLength={10} maxLength={3000} rows={5} placeholder="How can we help?" value={f.message}
          onChange={(e) => setF({ ...f, message: e.target.value })} data-testid="contact-message-input" />
        <span className="text-right text-[11px] text-sage">{f.message.length}/3000</span>
      </div>
      <Button type="submit" className="w-fit" disabled={send.isPending || f.message.trim().length < 10 || !name.trim() || !email} data-testid="contact-submit-button">
        <Send className="size-4" /> {send.isPending ? "Sending…" : "Send message"}
      </Button>
    </form>
  );
}
