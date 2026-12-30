import { useState } from "react";
import { skillBadgeSrc } from "@/components/SkillBadges";
import { Link, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Check, Clock, Download, ExternalLink, Lock, MapPin, NotebookPen, Share2, Undo2, Video } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { LogDialog } from "@/components/LogDialog";
import { EmptyState, PageHeader, Panel } from "@/components/ui-kit";
import { apiGet, apiPost, apiPut, errorMessage } from "@/lib/api";
import { useActiveDog, useConfig, useMe } from "@/lib/hooks";
import { shareSkillCard } from "@/lib/shareCard";
import { downloadSkillCertificate } from "@/lib/certificate";
import type { SkillProgress, StageState } from "@/lib/types";
import { cn } from "@/lib/utils";

const STATUS: Record<StageState["status"], { label: string; cls: string }> = {
  locked: { label: "Locked", cls: "text-sage/70" },
  available: { label: "Ready to start", cls: "text-sage" },
  in_progress: { label: "In progress", cls: "text-[#8C6A38]" },
  pending_approval: { label: "Awaiting trainer approval", cls: "text-[#8C6A38]" },
  completed: { label: "Completed", cls: "text-forest" },
};

export default function SkillDetail() {
  const { slug } = useParams();
  const qc = useQueryClient();
  const { data: me } = useMe();
  const { data: cfg } = useConfig();
  const { activeDog } = useActiveDog();
  const [logFor, setLogFor] = useState<number | null>(null);
  const [videoUrl, setVideoUrl] = useState<string | null>(null);
  const key = ["skill-progress", activeDog?.id, slug];
  const { data: p, isError, isLoading } = useQuery({
    queryKey: key,
    queryFn: () => apiGet<SkillProgress>(`/dogs/${activeDog!.id}/skills/${slug}/progress`),
    enabled: !!activeDog,
  });
  const after = (data: SkillProgress) => {
    qc.setQueryData(key, data);
    void qc.invalidateQueries({ queryKey: ["overview"] });
    void qc.invalidateQueries({ queryKey: ["dog-skills"] });
    void qc.invalidateQueries({ queryKey: ["points-history"] });
    void qc.invalidateQueries({ queryKey: ["rewards"] });
  };
  const check = useMutation({
    mutationFn: ({ n, checked }: { n: number; checked: number[] }) => apiPut<SkillProgress>(`/dogs/${activeDog!.id}/skills/${slug}/stages/${n}/checks`, { checked }),
    onSuccess: after,
    onError: (e) => toast.error(errorMessage(e)),
  });
  const undo = useMutation({
    mutationFn: (n: number) => apiPost<SkillProgress>(`/dogs/${activeDog!.id}/skills/${slug}/stages/${n}/undo`),
    onSuccess: (data, n) => {
      after(data);
      toast.success(n === 4 ? "Mastery submission withdrawn" : cfg?.rewards_visible ? "Level marked as not complete — points removed" : "Level marked as not complete");
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const complete = useMutation({
    mutationFn: (n: number) => apiPost<SkillProgress>(`/dogs/${activeDog!.id}/skills/${slug}/stages/${n}/complete`),
    onSuccess: (data, n) => {
      after(data);
      const st = data.skill.stages.find((s) => s.number === n);
      toast.success(n === 4 ? "Sent to your trainer for Mastery approval" : cfg?.rewards_visible ? `${st?.title} complete! +${st?.points} pts` : `${st?.title} complete!`);
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const submitMastery = useMutation({
    mutationFn: ({ url }: { url: string }) =>
      apiPost<SkillProgress>(`/dogs/${activeDog!.id}/skills/${slug}/stages/4/submit-mastery`, { method: "video", video_url: url }),
    onSuccess: (data) => {
      after(data);
      toast.success("Sent to your trainer for Mastery approval");
    },
    onError: (e) => toast.error(errorMessage(e)),
  });

  return (
    <div>
      <Link to="/skills" className="mb-4 inline-flex items-center gap-1.5 text-sm text-sage hover:text-forest" data-testid="skill-back-link">
        <ArrowLeft className="size-4" /> All skills
      </Link>
      <PageHeader title={p?.skill.name ?? "Skill"} intro={p?.skill.description} />
      {slug === "livestock-calm" && (
        <>
          <Panel className="mb-4 border-[#DCCB9E] bg-cream/60" title="Give wildlife space" testId="livestock-calm-wildlife-note">
            <p className="text-sm leading-relaxed text-sage">Even a well-trained dog can disturb wildlife when curiosity takes over. When you’re unsure whether animals are nearby, keep your dog in sight so you can see what they’re doing, or keep them on a lead. Deer can be hidden in woodland and hares can be hunkered down in fields, but your dog may smell them before you spot them.</p>
          </Panel>
          <Panel className="mb-5 bg-gradient-to-br from-white to-cream/60" title="Suggested sheep-awareness trainers" testId="sheep-awareness-trainers">
            <p className="mb-3 text-sm text-sage">For extra support with sheep awareness, you could contact either of these trainers directly:</p>
            <div className="flex flex-wrap gap-2">
              <a href="https://www.harburndogacademy.co.uk/about-4" target="_blank" rel="noreferrer" className="inline-flex min-h-10 items-center gap-1.5 rounded-full border border-tan bg-white px-3 py-2 text-sm font-semibold text-forest underline-offset-2 hover:bg-cream hover:underline" data-testid="sheep-trainer-harburn-link">
                Harburn Dog Academy <ExternalLink className="size-4" aria-hidden />
              </a>
              <a href="https://www.facebook.com/p/K9s-On-The-Wildside-100067528243833/?locale=en_GB" target="_blank" rel="noreferrer" className="inline-flex min-h-10 items-center gap-1.5 rounded-full border border-tan bg-white px-3 py-2 text-sm font-semibold text-forest underline-offset-2 hover:bg-cream hover:underline" data-testid="sheep-trainer-k9s-link">
                K9s On The Wildside <ExternalLink className="size-4" aria-hidden />
              </a>
            </div>
            <p className="mt-3 text-xs text-sage">These are independent suggestions. Please check each trainer’s approach, availability and suitability for your dog.</p>
          </Panel>
        </>
      )}
      {!activeDog && <EmptyState>Add a dog to start this skill.</EmptyState>}
      {isLoading && <div className="h-40 animate-pulse rounded-[14px] bg-cream/60" />}
      {isError && <EmptyState>This skill couldn't be found.</EmptyState>}
      {p && !p.unlocked && (
        <Panel className="mb-4 border-brick/50" testId="skill-locked-banner">
          <p className="flex items-center gap-2 text-sm text-forest">
            <Lock className="size-4" /> This skill is locked for {activeDog?.name}. Unlock it to start Level 1.
          </p>
        </Panel>
      )}
      {p?.passed && (
        <Panel className="mb-4 bg-forest text-cream" testId="skill-passed-banner">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <img src={skillBadgeSrc(p.skill.slug)} alt={`${p.skill.name} badge`} className="size-16 animate-rise rounded-full ring-2 ring-cream/40" data-testid="skill-passed-badge" />
              <p className="font-heading text-lg">Skill Master — {activeDog?.name} has passed {p.skill.name} and earned its badge.</p>
            </div>
            {activeDog && (
              <Button variant="secondary" size="sm" onClick={() => void downloadSkillCertificate(activeDog.id, p.skill.slug, activeDog.name)} data-testid="skill-certificate-button">
                <Download className="size-4" /> Download certificate
              </Button>
            )}
            {activeDog && (
              <Button variant="secondary" size="sm" onClick={() => void shareSkillCard({ dogName: activeDog.name, skillName: p.skill.name, ownerName: me?.first_name || "their owner" })} data-testid="skill-share-button">
                <Share2 className="size-4" /> Share
              </Button>
            )}
          </div>
        </Panel>
      )}
      <ol className="relative grid gap-4 border-l-2 border-cream pl-5" data-testid="skill-stages">
        {p?.skill.stages.map((st) => {
          const s = p.stages.find((x) => x.number === st.number)!;
          const done = s.status === "completed";
          const editable = s.accessible && !done && s.status !== "pending_approval";
          const allTicked = s.checked.length >= s.checklist.length;
          const laterDone = p.stages.some((x) => x.number > st.number && x.number !== 5 && (x.status === "completed" || x.status === "pending_approval"));
          const canUndo = (s.status === "pending_approval" || (done && st.number !== 4)) && (st.number === 5 || !laterDone);
          const hidden = !s.accessible && !done && s.status !== "pending_approval";
          const prev = p.skill.stages.find((x) => x.number === (st.number === 5 ? 4 : st.number - 1));
          const currentVideoUrl = videoUrl ?? s.video_url;
          return (
            <li key={st.number} className="relative" data-testid={`skill-stage-${st.number}`}>
              <span className={cn("absolute top-5 -left-[29px] flex size-4 items-center justify-center rounded-full border-2", done ? "border-forest bg-forest text-cream" : "border-tan bg-white")}>
                {done && <Check className="size-2.5" />}
              </span>
              <Panel className={cn(!s.accessible && !done && "opacity-60", st.optional && "border-dashed border-[#CDBB8A]")}>
                <div className="flex flex-wrap items-baseline justify-between gap-2">
                  <h3 className="text-lg font-semibold text-forest">{st.title}</h3>
                  <span className="flex items-center gap-1.5">
                    {st.optional && <span className="rounded-full border border-[#CDBB8A] px-2 py-0.5 text-[11px] font-semibold text-[#8C6A38]">Optional achievement</span>}
                    {cfg?.rewards_visible && <span className="rounded-full bg-moss-soft px-2.5 py-0.5 text-xs font-semibold text-forest">+{st.points} pts</span>}
                  </span>
                </div>
                <div className={cn("mt-1 text-[11px] font-semibold tracking-[0.1em] uppercase", STATUS[s.status].cls)} data-testid={`skill-stage-${st.number}-status`}>
                  {s.status === "pending_approval" && <Clock className="mr-1 inline size-3" />}
                  {STATUS[s.status].label}
                </div>
                {st.optional && <p className="mt-1 text-xs text-sage">Beyond Level 4. Never required to complete the skill, earn the certificate or progress.</p>}
                {st.number === 4 && <p className="mt-1 text-xs text-sage">Mastery is confirmed by a Wild Hound trainer once you submit it.</p>}
                {hidden ? (
                  <p className="mt-3 flex items-center gap-1.5 text-sm text-sage" data-testid={`skill-stage-${st.number}-hidden`}>
                    <Lock className="size-3.5" /> {p.unlocked ? `Complete ${prev?.title ?? "the previous level"} to see this level.` : "Unlock this skill to see this level."}
                  </p>
                ) : (<>
                <dl className="mt-3 grid gap-2 text-sm">
                  {st.objectives && (
                    <div>
                      <dt className="text-[11px] tracking-[0.08em] text-sage uppercase">Objectives</dt>
                      <dd className="whitespace-pre-line text-forest/80" data-testid={`skill-stage-${st.number}-objectives`}>{st.objectives}</dd>
                    </div>
                  )}
                  {st.instructions && (
                    <div>
                      <dt className="text-[11px] tracking-[0.08em] text-sage uppercase">Instructions</dt>
                      <dd className="whitespace-pre-line text-forest/80">{st.instructions}</dd>
                    </div>
                  )}
                  {st.guidance && (
                    <div>
                      <dt className="text-[11px] tracking-[0.08em] text-sage uppercase">Trainer guidance</dt>
                      <dd className="whitespace-pre-line text-forest/80">{st.guidance}</dd>
                    </div>
                  )}
                </dl>
                {s.feedback && (
                  <p className="mt-3 rounded-lg bg-honey-soft p-3 text-sm text-honey" data-testid={`skill-stage-${st.number}-feedback`}>
                    <b>Trainer feedback:</b> {s.feedback}
                  </p>
                )}
                {st.number === 4 && !hidden && (
                  <section className="mt-4 rounded-xl border border-tan bg-cream/40 p-4" aria-labelledby="mastery-assessment-title" data-testid="stage-4-assessment-options">
                    <h4 id="mastery-assessment-title" className="font-heading text-lg text-forest">Show your dog’s skills to a Wild Hound evaluator</h4>
                    <p className="mt-1 text-sm text-sage">Book an in-person assessment for this skill, or send a link to a video for the trainer to review.</p>
                    {s.status === "pending_approval" ? (
                      <div className="mt-3 text-sm text-forest" data-testid="stage-4-submission-summary">
                        {s.submission_method === "video" ? (
                          <a className="inline-flex items-center gap-1.5 underline underline-offset-2" href={s.video_url} target="_blank" rel="noopener noreferrer">
                            <Video className="size-4" /> View submitted video <ExternalLink className="size-3.5" />
                          </a>
                        ) : <span className="inline-flex items-center gap-1.5"><MapPin className="size-4" /> In-person assessment requested</span>}
                      </div>
                    ) : editable ? (
                      <>
                        <div className="mt-3 grid gap-2 sm:grid-cols-2">
                          <Button variant="outline" render={<Link to={`/booking?kind=assessment&skill=${encodeURIComponent(slug ?? "")}`} />} data-testid="stage-4-in-person-option">
                            <MapPin className="size-4" /> Book an in-person assessment
                          </Button>
                          <div className="flex items-center gap-2 text-sm font-medium text-forest"><Video className="size-4" /> Submit a video link</div>
                        </div>
                        <label className="mt-3 grid gap-1.5 text-sm font-medium text-forest" htmlFor="stage-4-video-url">
                            External video link
                            <input id="stage-4-video-url" type="url" inputMode="url" placeholder="https://…" value={currentVideoUrl} onChange={(e) => setVideoUrl(e.target.value)} className="h-10 w-full rounded-lg border border-tan bg-white px-3 text-sm font-normal outline-none focus-visible:ring-2 focus-visible:ring-forest" data-testid="stage-4-video-url" />
                            <span className="text-xs font-normal text-sage">Set the video sharing permission so a Wild Hound trainer can watch it.</span>
                        </label>
                      </>
                    ) : null}
                  </section>
                )}
                <div className="mt-3 grid gap-2">
                  <div className="text-[11px] tracking-[0.08em] text-sage uppercase">Exercises</div>
                  {s.checklist.map((item, i) => (
                    <label key={i} className="flex items-start gap-2.5 text-sm text-forest">
                      <Checkbox
                        checked={s.checked.includes(i) || done}
                        disabled={!editable || check.isPending}
                        onCheckedChange={(v) =>
                          check.mutate({ n: st.number, checked: v ? [...s.checked, i] : s.checked.filter((x) => x !== i) })
                        }
                        data-testid={`skill-stage-${st.number}-check-${i}`}
                      />
                      <span className="pt-px">{item}</span>
                    </label>
                  ))}
                </div>
                </>)}
                <div className="mt-4 flex flex-wrap gap-2">
                  {editable && (
                    st.number === 4 ? (
                        <Button disabled={!allTicked || !currentVideoUrl.trim() || submitMastery.isPending} onClick={() => submitMastery.mutate({ url: currentVideoUrl })} data-testid="skill-stage-4-complete-button">
                          Submit video for review
                        </Button>
                      ) : (
                        <Button disabled={!allTicked || complete.isPending} onClick={() => complete.mutate(st.number)} data-testid={`skill-stage-${st.number}-complete-button`}>
                          {`Complete ${st.optional ? "Stretch Goal" : "level"}`}
                        </Button>
                    )
                  )}
                  {canUndo && (
                    <Button variant="ghost" disabled={undo.isPending}
                      onClick={() => window.confirm(s.status === "pending_approval" ? "Withdraw your Mastery submission?" : cfg?.rewards_visible ? `Mark ${st.title} as not complete? The points for it will be removed.` : `Mark ${st.title} as not complete?`) && undo.mutate(st.number)}
                      data-testid={`skill-stage-${st.number}-undo-button`}>
                      <Undo2 className="size-4" /> {s.status === "pending_approval" ? "Withdraw submission" : "Undo complete"}
                    </Button>
                  )}
                  {s.accessible && (
                    <Button variant="outline" onClick={() => setLogFor(st.number)} data-testid={`skill-stage-${st.number}-log-button`}>
                      <NotebookPen className="size-4" /> Log practice
                    </Button>
                  )}
                </div>
              </Panel>
            </li>
          );
        })}
      </ol>
      {logFor !== null && <LogDialog open onClose={() => setLogFor(null)} defaults={{ skill_slug: slug, stage: logFor }} />}
    </div>
  );
}
