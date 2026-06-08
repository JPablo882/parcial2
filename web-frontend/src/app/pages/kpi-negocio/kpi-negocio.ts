import {
  Component,
  OnInit,
  ChangeDetectorRef
} from '@angular/core';

import { CommonModule } from '@angular/common';

import {
  HttpClient,
  HttpClientModule
} from '@angular/common/http';

import { environment } from '../../../environments/environment';

import Chart from 'chart.js/auto';

@Component({
  selector: 'app-kpi-negocio',
  standalone: true,
  imports: [
    CommonModule,
    HttpClientModule
  ],
  templateUrl: './kpi-negocio.html',
  styleUrl: './kpi-negocio.scss'
})
export class KpiNegocio implements OnInit {

  kpi: any = null;

  loading = true;

  private API_URL = environment.apiUrl;

  constructor(
    private http: HttpClient,
    private cdr: ChangeDetectorRef
  ) {}

  ngOnInit(): void {

  const tallerId = localStorage.getItem('taller_id');

  console.log('TALLER KPI:', tallerId);

  if (!tallerId) {

    console.error('No existe taller_id en localStorage');

    this.loading = false;

    return;
  }

  this.http.get<any>(
    `${this.API_URL}/kpi-negocio/${tallerId}`
  )
  .subscribe({

    next: (resp) => {

      console.log('KPI:', resp);

      this.kpi = resp;

      this.loading = false;

      this.cdr.detectChanges();

      setTimeout(() => {

        console.log(
          document.getElementById('graficoCotizaciones')
        );

        this.crearGraficos();

      }, 500);

    },

    error: (err) => {

      console.error('ERROR KPI:', err);

      this.loading = false;

      this.cdr.detectChanges();

    }

  });

}

  crearGraficos(): void {

    const cotizaciones =
      document.getElementById(
        'graficoCotizaciones'
      ) as HTMLCanvasElement;

    const incidentes =
      document.getElementById(
        'graficoIncidentes'
      ) as HTMLCanvasElement;

    const finanzas =
      document.getElementById(
        'graficoFinanzas'
      ) as HTMLCanvasElement;
    console.log('COTIZACIONES:', cotizaciones);
    console.log('INCIDENTES:', incidentes);
    console.log('FINANZAS:', finanzas);

    if (
      !cotizaciones ||
      !incidentes ||
      !finanzas
    ) {

      console.error(
        'No se encontraron los canvas'
      );

      return;

    }

    new Chart(cotizaciones, {

      type: 'pie',

      data: {

        labels: [
          'Aceptadas',
          'Pendientes',
          'Rechazadas'
        ],

        datasets: [{
          data: [
            this.kpi.aceptadas,
            this.kpi.cotizaciones_pendientes,
            this.kpi.cotizaciones_rechazadas
          ]
        }]
      }

    });

    new Chart(incidentes, {

      type: 'bar',

      data: {

        labels: [
          'Pendientes',
          'Atendiendo',
          'Finalizados',
          'Cancelados'
        ],

        datasets: [{
          label: 'Incidentes',
          data: [
            this.kpi.pendientes,
            this.kpi.atendiendo,
            this.kpi.finalizados,
            this.kpi.cancelados
          ]
        }]
      }

    });

    new Chart(finanzas, {

      type: 'bar',

      data: {

        labels: [
          'Ingresos',
          'Comisiones'
        ],

        datasets: [{
          label: 'Bs.',
          data: [
            this.kpi.ingresos,
            this.kpi.comisiones
          ]
        }]
      }

    });

  }

}