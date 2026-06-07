import { Component, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { HttpClient } from '@angular/common/http';
import { FormsModule } from '@angular/forms';
import { Router } from '@angular/router';
import { environment } from '../../../environments/environment';
import { ChangeDetectorRef } from '@angular/core';
@Component({
  selector: 'app-saldo',
  standalone: true,
  imports: [CommonModule, FormsModule],
  templateUrl: './saldo.component.html',
  styleUrls: ['./saldo.component.scss']
})
export class SaldoComponent implements OnInit {
  saldo = 0;
  totalServicios = 0;
  comision = 0;
  loading = true;

  montoRecarga: number = 0;
  
  private API_URL = environment.apiUrl;

  constructor(
  private http: HttpClient,
  private router: Router,
  private cdr: ChangeDetectorRef
) {}

  ngOnInit(): void {

  const tallerId =
    localStorage.getItem('taller_id')
    || '05eed4ee-b1a6-4937-b3ab-39c723e3f711';

  console.log('TALLER ID:', tallerId);

  this.http.get<any>(
    `${this.API_URL}/taller/saldo/${tallerId}`
  )
  .subscribe({

    next: (res) => {

      console.log('RESPUESTA:', res);

      this.saldo = res.saldo || 0;
      this.totalServicios = res.total_servicios || 0;
      this.comision = res.comision || 0;
      this.loading = false;
      this.cdr.detectChanges();

    },

    error: (err) => {

      console.log('ERROR:', err);

      this.loading = false;

    }

  });

}

  recargarSaldo(): void {

  if (
    !this.montoRecarga ||
    this.montoRecarga <= 0
  ) {

    alert(
      'Ingresa un monto válido'
    );

    return;

  }

  this.router.navigate(
    ['/pasarela-pago'],
    {
      queryParams: {
        monto: this.montoRecarga
      }
    }
  );

}
}
