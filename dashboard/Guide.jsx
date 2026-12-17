import React from "react";
import Markdown from "react-markdown";
import gfm from "remark-gfm";
import french from "../docs/guide.fr.md";
import english from "../docs/guide.en.md";
import setup from "../docs/installation.md";
import docker from "../docs/docker.md";
import {language} from "./preferences";

const en=language==="en";
const chapters=(en?english:french).split(/^## /m).slice(1).map(block=>{
  const [heading,...lines]=block.trim().split("\n");
  const [slug,title]=heading.split(" · ");
  return {slug,title,body:lines.join("\n")};
});
chapters.push(
  {slug:"installation",title:en?"Installation & CLI (FR)":"Installation et commandes",body:setup.slice(setup.indexOf("\n"))},
  {slug:"docker",title:en?"Docker (FR)":"Serveur Docker",body:docker.slice(docker.indexOf("\n"))},
);
const links={"guide.fr.md#notifications":"notifications","installation.md":"installation","docker.md":"docker","guide.fr.md":"sessions","guide.fr.md#x--connecter-x":"x"};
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
