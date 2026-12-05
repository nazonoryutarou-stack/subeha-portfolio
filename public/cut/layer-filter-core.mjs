import {composedFilterStack,cloneFilterStack} from './filter-stack.mjs';
import {buildGradeFilter} from './fx-lab-core.mjs';
/* Never fall back to a main clip when a selected overlay disappears. */
export function resolveFxTarget(project,target){
 if(!target)return null;
 const list=target.kind==='layer'?project.overlays:target.kind==='clip'?project.clips:null;
 return list?.find(row=>row.id===target.id)||null;
}
export function layerFilterStyle(layer,{compareId=null,recording=false}={}){
 if(!recording&&compareId===layer.id)return 'none';
 return [buildGradeFilter(layer.grade),composedFilterStack(layer.filterStack)].filter(x=>x&&x!=='none').join(' ')||'none';
}
export function copyLayerFilters(project,id){
 const source=resolveFxTarget(project,{kind:'layer',id});if(!source)return 0;
 let count=0;for(const layer of project.overlays||[]){if(layer.id===id)continue;layer.filterStack=cloneFilterStack(source.filterStack);count++;}return count;
}
