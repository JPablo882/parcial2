import { Component, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { HttpClient, HttpClientModule } from '@angular/common/http';

import * as L from 'leaflet';

@Component({
  selector: 'app-frecuencia-accidentes',
  standalone: true,
  imports: [
    CommonModule,
    HttpClientModule
  ],
  templateUrl: './frecuencia-accidentes.html',
  styleUrl: './frecuencia-accidentes.scss'
})
export class FrecuenciaAccidentes implements OnInit {

  apiUrl = "http://3.138.184.140:8000/api";///aqui

  accidentes: any[] = [];

  map!: L.Map;

  constructor(
    private http: HttpClient
  ) {}

  ngOnInit(): void {

    this.crearMapa();

    this.cargarAccidentes();

  }

  crearMapa(): void {

    this.map = L.map('mapa').setView(
      [-17.7833, -63.1821],
      12
    );

    L.tileLayer(
      'https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',
      {
        attribution: 'OpenStreetMap'
      }
    ).addTo(this.map);
  }

  cargarAccidentes(): void {

    this.http.get<any[]>(
  `${this.apiUrl}/frecuencia-zonas`
).subscribe({

      next: (data) => {

        console.log('ACCIDENTES:', data);

        this.accidentes = data;

        data.forEach(accidente => {

          let color = 'green';
let radio = 12;

if (accidente.cantidad >= 3) {
  color = 'orange';
  radio = 18;
}

if (accidente.cantidad >= 5) {
  color = 'red';
  radio = 25;
}

          const marcador = L.circleMarker(
            [accidente.lat, accidente.lng],
            {
              radius: 10,
              color,
              fillColor: color,
              fillOpacity: 0.8
            }
          );

          marcador
            .addTo(this.map)
            .bindPopup(`
              <b>Prioridad:</b> ${accidente.prioridad}<br>
              <b>Estado:</b> ${accidente.status}
            `);

        });

      },

      error: (err) => {

        console.error(err);

      }

    });

  }

}