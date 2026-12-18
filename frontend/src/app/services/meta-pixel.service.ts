import { Injectable, PLATFORM_ID, inject } from '@angular/core';
import { isPlatformBrowser } from '@angular/common';

type PixelEvent = 'ViewContent' | 'AddToCart' | 'Purchase';

interface ProductEvent {
  /** Kodi i modelit, i njëjti me kolonën "id" të feed-it, që Meta t'i lidhë me katalogun. */
  content_ids: string[];
  value: number;
  content_name?: string;
  num_items?: number;
}

/** Ngjarjet e produktit për Meta Pixel. Pixel-i ngarkohet në index.html (jo te /admin). */
@Injectable({ providedIn: 'root' })
export class MetaPixelService {
  private readonly isBrowser = isPlatformBrowser(inject(PLATFORM_ID));

  track(event: PixelEvent, params: ProductEvent): void {
    if (!this.isBrowser) return;
    const fbq = (window as unknown as { fbq?: (...args: unknown[]) => void }).fbq;
    fbq?.('track', event, { ...params, content_type: 'product', currency: 'EUR' });
  }
}
