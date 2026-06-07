import { Component, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { ActivatedRoute, Router } from '@angular/router';
import { HttpClient } from '@angular/common/http';
import { environment } from '../../../environments/environment';

@Component({
  selector: 'app-pasarela-pago',
  standalone: true,
  imports: [
    CommonModule,
    FormsModule
  ],
  templateUrl: './pasarela-pago.html',
  styleUrl: './pasarela-pago.scss',
})
export class PasarelaPago implements OnInit {

  monto = 0;

  metodo = 'tarjeta';

  numeroTarjeta = '';

  fecha = '';

  cvv = '';

  private API_URL = environment.apiUrl;

  constructor(
    private route: ActivatedRoute,
    private router: Router,
    private http: HttpClient
  ) {}

  ngOnInit(): void {

    this.route.queryParams.subscribe(params => {

      this.monto = Number(
        params['monto'] || 0
      );

    });

  }

  pagar(): void {

    const tallerId =
      localStorage.getItem(
        'taller_id'
      );

    if (!tallerId) {

      alert(
        'No se encontró taller'
      );

      return;

    }

    this.http.post<any>(
      `${this.API_URL}/taller/recargar-saldo`,
      {
        taller_id: tallerId,
        monto: this.monto
      }
    )
    .subscribe({

      next: () => {

        alert(
          '✅ Pago aprobado'
        );

        this.router.navigate(
          ['/saldo']
        );

      },

      error: (err) => {

        console.error(err);

        alert(
          'Error procesando pago'
        );

      }

    });

  }

}