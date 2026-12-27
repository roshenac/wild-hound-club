import type { Availability, Difficulty, Interest, Temperament } from "@/lib/types";

export const AVAIL: Record<Availability, string> = { weekday_mornings: "Weekday mornings", weekday_evenings: "Weekday evenings", weekends: "Weekends" };
export const INTERESTS: Record<Interest, string> = { hill_walks: "Hill walks", woodland: "Woodland", beaches: "Beaches", mantrailing: "Mantrailing", training: "Training", social: "Social walks" };
export const TEMPER: Record<Temperament, string> = { calm: "Calm around dogs", some_reactivity: "Some reactivity", reactive: "Reactive — needs space" };
export const DIFF: Record<Difficulty, string> = { easy: "Easy", moderate: "Moderate", challenging: "Challenging" };
