import StoreKit
import WebKit

@MainActor
final class WildHoundStoreBridge: NSObject, WKScriptMessageHandlerWithReply {
    static let membershipProductID = "club.wildhoundclub.membership.monthly"
    private var pendingTransactions: [UInt64: Transaction] = [:]

    nonisolated func userContentController(_ userContentController: WKUserContentController,
                                           didReceive message: WKScriptMessage,
                                           replyHandler: @escaping (Any?, String?) -> Void) {
        Task { @MainActor [weak self] in
            guard let self else {
                replyHandler(nil, "The purchase service is unavailable.")
                return
            }
            await self.handle(message.body, reply: replyHandler)
        }
    }

    private func handle(_ body: Any, reply: @escaping (Any?, String?) -> Void) async {
        guard let command = body as? [String: Any], let action = command["action"] as? String else {
            reply(nil, "Invalid purchase request.")
            return
        }

        do {
            switch action {
            case "productInfo":
                guard let product = try await Product.products(for: [Self.membershipProductID]).first else {
                    reply(["available": false, "productId": Self.membershipProductID], nil)
                    return
                }
                reply(["available": true, "productId": product.id, "displayPrice": product.displayPrice,
                       "period": "month"], nil)

            case "purchaseMembership":
                guard let tokenText = command["appAccountToken"] as? String,
                      let appAccountToken = UUID(uuidString: tokenText) else {
                    reply(nil, "Refresh your account before purchasing membership.")
                    return
                }
                guard let product = try await Product.products(for: [Self.membershipProductID]).first else {
                    reply(nil, "Membership purchase is unavailable right now.")
                    return
                }
                switch try await product.purchase(options: [.appAccountToken(appAccountToken)]) {
                case .success(let result):
                    guard case .verified(let transaction) = result else {
                        reply(nil, "Apple couldn’t verify this purchase.")
                        return
                    }
                    pendingTransactions[transaction.id] = transaction
                    reply(["status": "purchased", "productId": transaction.productID,
                           "transactionId": String(transaction.id),
                           "signedTransactionInfo": result.jwsRepresentation], nil)
                case .pending:
                    reply(["status": "pending"], nil)
                case .userCancelled:
                    reply(["status": "cancelled"], nil)
                @unknown default:
                    reply(nil, "Apple didn’t complete the purchase.")
                }

            case "restoreMembership":
                try await AppStore.sync()
                var transactions: [[String: Any]] = []
                for await result in Transaction.currentEntitlements {
                    guard case .verified(let transaction) = result,
                          transaction.productID == Self.membershipProductID else { continue }
                    transactions.append(["productId": transaction.productID,
                                         "transactionId": String(transaction.id),
                                         "signedTransactionInfo": result.jwsRepresentation])
                    pendingTransactions[transaction.id] = transaction
                }
                reply(["status": "restored", "transactions": transactions], nil)

            case "finishTransaction":
                guard let rawID = command["transactionId"] as? String,
                      let transactionID = UInt64(rawID),
                      let transaction = pendingTransactions.removeValue(forKey: transactionID) else {
                    reply(nil, "The purchase transaction was not found.")
                    return
                }
                await transaction.finish()
                reply(["status": "finished"], nil)

            default:
                reply(nil, "Unsupported purchase action.")
            }
        } catch {
            reply(nil, "Apple couldn’t complete that request. Please try again.")
        }
    }
}
