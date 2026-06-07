import { ComponentFixture, TestBed } from '@angular/core/testing';

import { FrecuenciaAccidentes } from './frecuencia-accidentes';

describe('FrecuenciaAccidentes', () => {
  let component: FrecuenciaAccidentes;
  let fixture: ComponentFixture<FrecuenciaAccidentes>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [FrecuenciaAccidentes],
    }).compileComponents();

    fixture = TestBed.createComponent(FrecuenciaAccidentes);
    component = fixture.componentInstance;
    fixture.detectChanges();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
