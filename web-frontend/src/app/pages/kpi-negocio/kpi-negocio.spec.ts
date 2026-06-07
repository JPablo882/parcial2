import { ComponentFixture, TestBed } from '@angular/core/testing';

import { KpiNegocio } from './kpi-negocio';

describe('KpiNegocio', () => {
  let component: KpiNegocio;
  let fixture: ComponentFixture<KpiNegocio>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [KpiNegocio],
    }).compileComponents();

    fixture = TestBed.createComponent(KpiNegocio);
    component = fixture.componentInstance;
    fixture.detectChanges();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
