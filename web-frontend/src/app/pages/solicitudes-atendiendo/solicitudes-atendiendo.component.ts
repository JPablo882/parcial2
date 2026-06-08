import { Component, OnInit, OnDestroy } from '@angular/core';
import { CommonModule } from '@angular/common';
import { HttpClient } from '@angular/common/http';
import { environment } from '../../../environments/environment';
import { ChangeDetectorRef } from '@angular/core';
@Component({
  selector: 'app-solicitudes-atendiendo',
  standalone: true,
  imports: [CommonModule],
  templateUrl: './solicitudes-atendiendo.component.html',
  styleUrls: ['./solicitudes-atendiendo.component.scss']
})
export class SolicitudesAtendiendoComponent implements OnInit, OnDestroy {
  solicitudes: any[] = [];
  loading = true;
  
  private API_URL = environment.apiUrl;
  intervalId: any;

  constructor(private http: HttpClient,private cdr: ChangeDetectorRef) {}

  ngOnInit(): void {
    this.cargarSolicitudes();

    // 🔄 Refresca el listado de servicios en atención cada 5 segundos
    this.intervalId = setInterval(() => {
      this.cargarSolicitudes();
    }, 5000);
  }

  cargarSolicitudes(): void {
    const tallerId = localStorage.getItem('taller_id');

    if (!tallerId) {
      this.loading = false;
      return;
    }

    this.http.get<any[]>(`${this.API_URL}/taller/solicitudes-atendiendo/${tallerId}`)
      .subscribe({
        next: (res) => {
          this.solicitudes = res || [];
          this.loading = false;
          this.cdr.detectChanges();
        },
        error: () => {
          this.solicitudes = [];
          this.loading = false;
          this.cdr.detectChanges();
        }
      });
  }

  finalizarServicio(id: string): void {
    if (!confirm('¿Confirmas que el servicio fue finalizado correctamente?')) return;

    this.http.put(`${this.API_URL}/incidentes/finalizar/${id}`, {})
      .subscribe({
        next: () => {
          alert('Servicio finalizado correctamente.');
          // Filtramos localmente para quitarlo de la vista al instante
          this.solicitudes = this.solicitudes.filter(s => s.id !== id);
          this.cargarSolicitudes();
          this.cdr.detectChanges();
        },
        error: () => alert('No se pudo finalizar el servicio.')
      });
  }

  ngOnDestroy(): void {
    // Limpia el intervalo para evitar fugas de memoria al cambiar de pestaña
    if (this.intervalId) {
      clearInterval(this.intervalId);
    }
  }
}