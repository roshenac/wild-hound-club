import { apiPost } from "@/lib/api";
import { confirmTerms } from "@/components/TermsDialog";
import { TERMS_VERSION } from "@/pages/Legal";

type StoreResult = { status?: "purchased" | "pending" | "cancelled" | "restored" | "finished"; transactionId?: string; signedTransactionInfo?: string; transactions?: Array<{ transactionId: string; signedTransactionInfo: string }> };
type NativeReply = { postMessage: (message: unknown) => Promise<StoreResult> };

declare global {
  interface Window {
    webkit?: { messageHandlers?: { wildHoundStore?: NativeReply } };
  }
}

const nativeStore = () => window.webkit?.messageHandlers?.wildHoundStore;
export const isAppleApp = () => !!nativeStore();
const send = async (action: string, details: Record<string, unknown> = {}) => {
  const store = nativeStore();
  if (!store) throw new Error("Apple purchases are only available in the Wild Hound iPhone app.");
  return store.postMessage({ action, ...details });
};

async function verify(signedTransactionInfo: string) {
  return apiPost<{ status: string; renews_at: string | null }>("/payments/apple/verify", {
    signed_transaction_info: signedTransactionInfo,
    terms_version: TERMS_VERSION,
  });
}

export async function purchaseAppleMembership(): Promise<"purchased" | "pending" | "cancelled"> {
  if (!await confirmTerms("membership")) return "cancelled";
  const account = await apiPost<{ app_account_token: string }>("/payments/apple/account");
  const result = await send("purchaseMembership", { appAccountToken: account.app_account_token });
  if (result.status === "pending" || result.status === "cancelled") return result.status;
  if (!result.signedTransactionInfo || !result.transactionId) throw new Error("Apple didn’t return a complete purchase.");
  await verify(result.signedTransactionInfo);
  await send("finishTransaction", { transactionId: result.transactionId });
  return "purchased";
}

export async function restoreAppleMembership(): Promise<boolean> {
  const result = await send("restoreMembership");
  let restored = false;
  for (const item of result.transactions ?? []) {
    await verify(item.signedTransactionInfo);
    await send("finishTransaction", { transactionId: item.transactionId });
    restored = true;
  }
  return restored;
}
