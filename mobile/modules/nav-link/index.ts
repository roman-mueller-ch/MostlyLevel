/**
 * Forwards Google Maps turn-by-turn directions to the MostlyLevel display over
 * Bluetooth. The work happens natively (a notification listener), so it goes on
 * with the screen locked. Android only.
 */

import { requireOptionalNativeModule } from 'expo';

/** What the Bluetooth link to the display is doing. */
export type NavLinkState = 'idle' | 'searching' | 'connecting' | 'connected' | 'no_bluetooth';

export type NavLinkStatus = {
  /** Notification access is granted to the app. */
  access: boolean;
  /** Directions are sent to the display. */
  send: boolean;
  /** Maps notifications are written to a file, for troubleshooting. */
  record: boolean;
  /** Records in that file. */
  count: number;
  link: NavLinkState;
};

type NavLinkModule = {
  status(): NavLinkStatus;
  setSend(on: boolean): void;
  setRecord(on: boolean): void;
  openAccessSettings(): void;
  clearRecords(): void;
};

/** Null where the native code is absent (iOS, tests, an older build). */
export default requireOptionalNativeModule<NavLinkModule>('NavLink');
