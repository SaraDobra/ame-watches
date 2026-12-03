import { SeoService } from '../services/seo.service';
import { Component, OnInit, PLATFORM_ID, inject, signal } from '@angular/core';
import { isPlatformBrowser } from '@angular/common';
import { Router, RouterLink } from '@angular/router';
import { CatalogService } from '../services/catalog.service';
import { Brand, ProductListItem } from '../models/catalog.models';
import { ProductCardComponent } from '../shared/product-card.component';
import { RevealDirective } from '../directives/reveal.directive';
import { SearchBoxComponent } from '../shared/search-box.component';

@Component({
  selector: 'app-home',
  imports: [RouterLink, ProductCardComponent, RevealDirective, SearchBoxComponent],
  templateUrl: './home.component.html',
  styleUrl: './home.component.scss'
})
export class HomeComponent implements OnInit {
  private readonly catalog = inject(CatalogService);
  private readonly seo = inject(SeoService);
  private readonly router = inject(Router);
  private readonly isBrowser = isPlatformBrowser(inject(PLATFORM_ID));

  featured = signal<ProductListItem[]>([]);
  brands = signal<Brand[]>([]);
  loaded = signal(false);
  failed = signal(false);

  readonly benefits = [
    { icon: 'shield', title: 'Garanci 1 vit', text: 'Çdo orë mbulohet nga garancia e amé watches për një vit të plotë.' },
    { icon: 'truck', title: 'Dërgesë falas', text: 'Porosia mbërrin te dera juaj pa kosto shtesë, në gjithë vendin.' },
    { icon: 'watch', title: 'Ora origjinale', text: 'Shesim vetëm modele autentike Casio dhe Q&Q.' },
    { icon: 'card', title: 'Pagesë e lehtë', text: 'Paguani në dorëzim ose me kartë, sipas zgjedhjes suaj.' }
  ];

  ngOnInit(): void {
    this.seo.setCanonical('/');
    if (!this.isBrowser) return;

    this.catalog.getProducts({ pageSize: 4, sort: 'Newest' }).subscribe({
      next: result => { this.featured.set(result.items); this.loaded.set(true); },
      error: () => { this.failed.set(true); this.loaded.set(true); }
    });
    this.catalog.getBrands().subscribe({ next: brands => this.brands.set(brands) });
  }

  brandCount(slug: string): string {
    const count = this.brands().find(b => b.slug === slug)?.productCount ?? 0;
    return count === 1 ? '1 model' : `${count} modele`;
  }

  /** Kërkimi në ballinë të çon te koleksioni me rezultatet. */
  search(text: string): void {
    const value = text.trim();
    this.router.navigate(['/ora'], { queryParams: value ? { search: value } : {} });
  }
}
