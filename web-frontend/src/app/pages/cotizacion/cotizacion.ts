import { Component, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { ActivatedRoute, Router } from '@angular/router';
import { HttpClient, HttpClientModule } from '@angular/common/http';

@Component({
  selector: 'app-cotizacion',
  standalone: true,
  imports: [
    CommonModule,
    FormsModule,
    HttpClientModule
  ],
  templateUrl: './cotizacion.html',
  styleUrls: ['./cotizacion.scss']
})
export class Cotizacion implements OnInit {

  apiUrl = 'http://3.138.184.140:8000/api/cotizaciones';

  incidenteId = '';

  descripcionProblema = '';

  tiempoEntregaDias = 3;

  items = [
    {
      descripcion_servicio: '',
      costo: 0
    }
  ];

  constructor(
    private http: HttpClient,
    private route: ActivatedRoute,
    private router: Router
  ) {}

  ngOnInit(): void {

    this.incidenteId =
      this.route.snapshot.paramMap.get('id') || '';

    console.log('========== COTIZACION ==========');
    console.log('INCIDENTE PARAM:', this.incidenteId);
    console.log(
      'LOCALSTORAGE CLIENTE:',
      localStorage.getItem('cliente_id')
    );
    console.log(
      'LOCALSTORAGE TALLER:',
      localStorage.getItem('taller_id')
    );
    console.log(
      'LOCALSTORAGE INCIDENTE:',
      localStorage.getItem('incidente_id')
    );
    console.log('===============================');
  }

  agregarItem() {
    this.items.push({
      descripcion_servicio: '',
      costo: 0
    });
  }

  eliminarItem(index: number) {
    this.items.splice(index, 1);
  }

  get total(): number {
    return this.items.reduce(
      (sum, item) => sum + Number(item.costo || 0),
      0
    );
  }

  enviarCotizacion() {

    const clienteId =
      localStorage.getItem('cliente_id');

    const tallerId =
      localStorage.getItem('taller_id');

    console.log('INCIDENTE:', this.incidenteId);
    console.log('CLIENTE:', clienteId);
    console.log('TALLER:', tallerId);

    const payload = {
      incidente_id: this.incidenteId,
      taller_id: tallerId,
      cliente_id: clienteId,
      descripcion_problema: this.descripcionProblema,
      tiempo_entrega_dias: this.tiempoEntregaDias,
      items: this.items
    };

    console.log('PAYLOAD:', payload);

    this.http.post(
    this.apiUrl, // 🚀 Al usar solo la variable, viajará limpio como http://3.138.184.140:8000:5000/api/cotizaciones
    payload
    )
    .subscribe({
      next: (resp) => {

        console.log('RESPUESTA:', resp);

        alert('Cotización enviada');

        this.router.navigate([
          '/dashboard'
        ]);
      },
      error: (err) => {

  console.log('ERROR COMPLETO:', err);

  console.log(
    'ERROR BODY:',
    err.error
  );

  alert(
    JSON.stringify(err.error)
  );
}
    });
  }

  rechazarCotizacion() {

    this.router.navigate([
      '/dashboard'
    ]);

  }

}