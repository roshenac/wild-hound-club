# iPhone app setup

The Xcode project is `WildHoundClub.xcodeproj`. It opens the Wild Hound website in a first-party web view and adds an Apple StoreKit purchase path for the existing £15/month club membership.

## App Store Connect

1. The bundle identifier `club.wildhoundclub.ios` and app record are registered. The App Store Connect Apple App ID is `6852920442`.
2. The auto-renewable subscription is created in the `Wild Hound Club Membership` group. Product ID: `club.wildhoundclub.membership.monthly`; duration: one month; UK price: £15.00. Apple’s calculated prices are configured for all 175 storefronts. The English (U.K.) display name is `Wild Hound Club` and the description is `Monthly club membership`.
3. The Paid Apps Agreement, tax forms, and UK bank account are active. Subscription and app review metadata still need completion before submission.
4. Set the app’s server notifications URL to `https://wildhound.club/api/payments/apple/notifications` for both production and sandbox.
5. Configure Xcode signing for the registered app identifier and the Apple Developer team. The current Xcode project uses a placeholder automatic-signing team selection.

## Server configuration

Install the new backend dependency from `backend/requirements.txt`, then configure:

- `APPLE_BUNDLE_ID=club.wildhoundclub.ios`
- `APPLE_APP_ID=6852920442` (needed for production verification)
- `APPLE_IAP_ENVIRONMENT=Sandbox` for development/TestFlight testing or `Production` for release
- `APPLE_ROOT_CERT_PATHS` as comma-separated file paths to Apple Root CA certificates in DER format, downloaded from [Apple PKI](https://www.apple.com/certificateauthority/)

The API rejects purchases unless Apple’s signed transaction verifies against the configured roots, bundle ID, product ID, and the signed account token for the currently signed-in Wild Hound member.

## Before submission

Test purchase, cancel, renew, refund, restore, and account deletion behaviour using Apple’s sandbox. Confirm the App Store Connect product identifier and bundle identifier match the values above. The app is not ready for App Store submission until the signing team, product record, Apple account agreements, and server environment are configured.
