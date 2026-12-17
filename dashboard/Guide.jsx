import React from "react";
import Markdown from "react-markdown";
import gfm from "remark-gfm";
import french from "../docs/guide.fr.md";
import english from "../docs/guide.en.md";
import dockerFr from "../docs/docker.fr.md";
import dockerEn from "../docs/docker.en.md";
import {language} from "./preferences";

const en=language==="en";
const chapters=(en?[english,dockerEn]:[french,dockerFr]).flatMap(doc=>doc.split(/^## /m).slice(1)).map(block=>{
  const [title,marker,...lines]=block.trim().split("\n");
  const slug=marker.match(/^<!-- chapter: (\w+) -->$/)[1];
  return {slug,title,body:lines.join("\n")};
});
const links={"docker.fr.md":"installation","docker.en.md":"installation"};
const components={
  a({href,children}){
    if(Object.hasOwn(links,href))return <a href={"#documentation/"+links[href]}>{children}</a>;
    if(!/^https?:\/\//.test(href))return <code>{children}</code>;
    return <a href={href} target="_blank" rel="noopener noreferrer">{children}</a>;
  },
  table({children}){return <div className="manualTable"><table>{children}</table></div>}
};
export default function Guide({topic,margin}) {
  const active=chapters.find(c=>c.slug===topic)||chapters[0];
  return <div className="manual">
    <div className="card chapters">
      {chapters.map(({slug,title})=><a key={slug} href={"#documentation/"+slug}
        aria-current={active.slug===slug?"page":undefined}>
        {title}
      </a>)}
    </div>
    <article className="card padded">
      <h2>{active.title}</h2>
      {active.slug==="portefeuilles" && <p>{en?"Session margin threshold":"Seuil de marge de la session"} · <strong>{margin} %</strong></p>}
      <Markdown skipHtml remarkPlugins={[gfm]} components={components}>{active.body}</Markdown>
    </article>
  </div>
}
